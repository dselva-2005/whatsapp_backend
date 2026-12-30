
import logging
import os
import time

from flask import Blueprint, request, jsonify
from PIL import Image, ImageDraw, ImageFont
import qrcode

from app.config import Config
from app.db import claim_message, complete_message, release_message

from app.tasks.queue import enqueue

from app.messaging.manager import MessageManager
from app.messaging.request import MessageRequest

from app.users.manager import UserManager
from app.users.repository import UserRepository
from app.users.models import UserState

from app.coupons.manager import CouponManager
from app.coupons.repository import CouponRepository
from app.coupons.models import CouponStatus, ReservationResult


webhook_bp = Blueprint("webhook", __name__)


# -------------------------------------------------
# Logging
# -------------------------------------------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
)

logger = logging.getLogger("whatsapp_webhook")


# -------------------------------------------------
# Dependencies
# -------------------------------------------------

message_manager = MessageManager()

user_manager = UserManager(UserRepository())
coupon_manager = CouponManager(CouponRepository())


# -------------------------------------------------
# Project paths
# -------------------------------------------------

BASE_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..")
)

STATIC_DIR = os.path.join(BASE_DIR, "static")
IMAGE_DIR = os.path.join(STATIC_DIR, "images")
GENERATED_DIR = os.path.join(IMAGE_DIR, "generated")

BASE_COUPON_PATH = os.path.join(IMAGE_DIR, "base_coupon.png")
FONT_PATH = os.path.join(STATIC_DIR, "fonts", "DejaVuSans-Bold.ttf")

logger.info("BASE_DIR=%s", BASE_DIR)
logger.info("BASE_COUPON_PATH=%s", BASE_COUPON_PATH)
logger.info("FONT_PATH=%s", FONT_PATH)


# -------------------------------------------------
# Coupon image generation
# -------------------------------------------------

def generate_coupon(name: str, phone: str) -> str:
    logger.info(
        "Generating coupon for %s | name='%s'",
        phone,
        name,
    )

    os.makedirs(GENERATED_DIR, exist_ok=True)

    img = Image.open(BASE_COUPON_PATH).convert("RGB")
    draw = ImageDraw.Draw(img)

    # Text configuration
    FONT_SIZE = 30
    Y_NAME = 1000
    Y_PHONE = 1050
    LEFT_PERCENT = 0.25

    # QR configuration
    QR_SIZE = 260
    TEXT_TO_QR_GAP = 110

    font = ImageFont.truetype(FONT_PATH, FONT_SIZE)

    name = name.strip()[:25]
    safe_phone = "".join(c for c in phone if c.isdigit())

    img_width, _ = img.size
    x_text = int(img_width * LEFT_PERCENT)

    draw.text(
        (x_text, Y_NAME),
        name,
        fill="white",
        font=font,
    )

    draw.text(
        (x_text, Y_PHONE),
        f"Mobile: {safe_phone}",
        fill="white",
        font=font,
    )

    qr = qrcode.QRCode(
        version=None,
        error_correction=qrcode.constants.ERROR_CORRECT_Q,
        box_size=10,
        border=2,
    )

    qr.add_data(safe_phone)
    qr.make(fit=True)

    qr_img = qr.make_image(
        fill_color="black",
        back_color="white",
    ).convert("RGB")

    qr_img = qr_img.resize(
        (QR_SIZE, QR_SIZE),
        Image.LANCZOS,
    )

    qr_x = (img_width - QR_SIZE) // 2
    qr_y = Y_PHONE + TEXT_TO_QR_GAP

    img.paste(qr_img, (qr_x, qr_y))

    timestamp = int(time.time())
    filename = f"coupon_{safe_phone}_{timestamp}.png"

    output_path = os.path.join(GENERATED_DIR, filename)
    img.save(output_path)

    image_url = (
        f"{Config.BASE_URL}/static/images/generated/{filename}"
    )

    logger.info("Coupon generated: %s", output_path)
    logger.info("Public image URL: %s", image_url)

    return image_url


# -------------------------------------------------
# Messaging
# -------------------------------------------------

def send_text(
    to: str,
    text: str,
    phone_number_id: str,
):
    message = message_manager.create_text(text)

    message_request = MessageRequest(
        recipient=to,
        message=message,
        phone_number_id=phone_number_id,
    )

    logger.info(
        "Queueing text message | recipient=%s | sender_id=%s",
        to,
        phone_number_id,
    )

    enqueue(message_request)


def send_image(
    to: str,
    image_url: str,
    phone_number_id: str,
    caption: str = "",
):
    message = message_manager.create_image(
        image_url=image_url,
        caption=caption,
    )

    message_request = MessageRequest(
        recipient=to,
        message=message,
        phone_number_id=phone_number_id,
    )

    logger.info(
        "Queueing image message | recipient=%s | sender_id=%s",
        to,
        phone_number_id,
    )

    enqueue(message_request)


# -------------------------------------------------
# Coupon issuance
# -------------------------------------------------

def issue_coupon(
    phone: str,
    name: str,
    phone_number_id: str,
):
    """
    Reserve a coupon or retry an existing failed coupon.

    A retry reuses the existing coupon and does not consume
    additional quota.
    """

    reservation = coupon_manager.reserve_coupon(phone)

    if reservation.result == ReservationResult.QUOTA_REACHED:
        logger.warning("Coupon quota reached")

        send_text(
            phone,
            "🚫 இன்று கூப்பன் அளவு முடிந்துவிட்டது.",
            phone_number_id,
        )
        return

    if reservation.result == ReservationResult.NOT_FOUND:
        logger.error("Cannot issue coupon: user not found")
        return

    if reservation.result == ReservationResult.NOT_ELIGIBLE:
        logger.warning("User is not eligible for coupon")
        return

    if reservation.result == ReservationResult.ALREADY_EXISTS:
        coupon = reservation.coupon

        if coupon is None:
            logger.error("Existing coupon was not returned")
            return

        if coupon.status != CouponStatus.FAILED:
            logger.info(
                "Coupon already exists for %s | status=%s",
                phone,
                coupon.status.value,
            )

            send_text(
                phone,
                "நீங்கள் ஏற்கனவே கூப்பனுக்கு பதிவு செய்துவிட்டீர்கள்!",
                phone_number_id,
            )
            return

        logger.info("Retrying failed coupon for %s", phone)

    elif reservation.result == ReservationResult.CREATED:
        logger.info("Coupon reserved for %s", phone)

    try:
        image_url = generate_coupon(name, phone)

        if not coupon_manager.save_image_path(phone, image_url):
            raise RuntimeError("Could not save coupon image reference")

        send_text(
            phone,
            "🎉 கலிபா ஹைடெக் மொபைல்ஸ் திறப்பு விழா ஆஃபர் உறுதி செய்யப்பட்டது!",
            phone_number_id,
        )

        send_image(
            phone,
            image_url,
            phone_number_id,
            "🎟️ இந்த கூப்பனை கடையில் காட்டவும்",
        )

        # Only mark queued after enqueue operations succeed.
        if not coupon_manager.mark_queued(phone):
            raise RuntimeError("Could not update coupon queue status")

        logger.info("Coupon queued successfully for %s", phone)

    except Exception:
        logger.exception("Coupon issuance failed for %s", phone)

        coupon_manager.mark_failed(phone)
        raise


# -------------------------------------------------
# Incoming message processing
# -------------------------------------------------

def process_incoming_message(
    message: dict,
    phone_number_id: str,
):
    message_id = message.get("id")

    if message_id:
        if not claim_message(message_id):
            logger.info(
                "Duplicate incoming message ignored: %s",
                message_id,
            )
            return

    try:
        _process_incoming_message(
            message,
            phone_number_id,
        )

        if message_id:
            complete_message(message_id)

    except Exception:
        if message_id:
            release_message(message_id)

        raise


def _process_incoming_message(
    message: dict,
    phone_number_id: str,
):
    from_number = message["from"]
    msg_type = message["type"]

    logger.info(
        "Incoming message | recipient=%s | type=%s | sender_id=%s",
        from_number,
        msg_type,
        phone_number_id,
    )

    user = user_manager.get_user(from_number)

    state = user.state if user else UserState.START

    text_body = ""

    if msg_type == "text":
        text_body = message["text"]["body"].strip()

    logger.info("User state: %s", state.value)

    # -------------------------------------------------
    # START
    # -------------------------------------------------

    if state == UserState.START:
        if msg_type != "text":
            logger.info("START: non-text message ignored")
            return

        if "khalifa melur" not in text_body.lower():
            logger.info("START: keyword mismatch")
            return

        user_manager.get_or_create(from_number)

        user_manager.update_state(
            from_number,
            UserState.ASKED_NAME,
        )

        logger.info("User state updated to ASKED_NAME")

        send_text(
            from_number,
            "வணக்கம் கலிபா ஹைடெக் மொபைல்ஸ் திறப்பு விழா ஆஃபர் பெற உங்களது பெயரை உள்ளிடவும்",
            phone_number_id,
        )

        return

    # -------------------------------------------------
    # NAME RECEIVED
    # -------------------------------------------------

    if state == UserState.ASKED_NAME:
        if msg_type != "text":
            logger.info("ASKED_NAME: non-text message ignored")
            return

        name = text_body.strip()

        if not name:
            send_text(
                from_number,
                "தயவுசெய்து உங்களது பெயரை உள்ளிடவும்.",
                phone_number_id,
            )
            return

        logger.info("Name received: %s", name)

        if not user_manager.register_name(from_number, name):
            raise RuntimeError("Could not register user name")

        logger.info("User registration completed")

        issue_coupon(
            from_number,
            name,
            phone_number_id,
        )
        return

    # -------------------------------------------------
    # COMPLETED
    # -------------------------------------------------

    if state == UserState.COMPLETED:
        if msg_type != "text":
            return

        if "khalifa melur" not in text_body.lower():
            logger.info("COMPLETED: keyword mismatch")
            return

        # If quota was previously exhausted, the user can retry
        # registration after quota becomes available.
        coupon = coupon_manager.get_coupon(from_number)

        if coupon is None:
            if not user or not user.name:
                logger.error("Completed user has no registered name")
                return

            logger.info("User has no coupon; attempting issuance again")

            issue_coupon(
                from_number,
                user.name,
                phone_number_id,
            )
            return

        logger.info(
            "User already has a coupon | status=%s",
            coupon.status.value,
        )

        send_text(
            from_number,
            "நீங்கள் ஏற்கனவே கூப்பனுக்கு பதிவு செய்துவிட்டீர்கள்!",
            phone_number_id,
        )

        return


# -------------------------------------------------
# Meta status processing
# -------------------------------------------------

def process_status(status: dict):
    wamid = status.get("id")
    meta_status = status.get("status")

    if not wamid or not meta_status:
        logger.warning("Incomplete Meta status event")
        return

    updated = coupon_manager.update_delivery_status(
        wamid,
        meta_status,
    )

    if updated:
        logger.info(
            "Coupon delivery status updated | wamid=%s | status=%s",
            wamid,
            meta_status,
        )
    else:
        logger.info(
            "Status event not applied | wamid=%s | status=%s",
            wamid,
            meta_status,
        )


# -------------------------------------------------
# Webhook event processing
# -------------------------------------------------

def handle_event(payload: dict):
    for entry in payload.get("entry", []):
        for change in entry.get("changes", []):
            value = change.get("value", {})

            metadata = value.get("metadata", {})
            phone_number_id = metadata.get("phone_number_id")

            if not phone_number_id:
                logger.warning(
                    "Webhook missing phone_number_id; skipping change"
                )
                continue

            for message in value.get("messages", []):
                process_incoming_message(
                    message,
                    phone_number_id,
                )

            for status in value.get("statuses", []):
                process_status(status)


# -------------------------------------------------
# Webhook endpoints
# -------------------------------------------------

@webhook_bp.route("/webhook", methods=["GET"])
def verify():
    if request.args.get("hub.verify_token") == Config.VERIFY_TOKEN:
        return request.args.get("hub.challenge"), 200

    return "Forbidden", 403


@webhook_bp.route("/webhook", methods=["POST"])
def webhook():
    data = request.get_json(silent=True)

    if not data:
        logger.warning("Empty webhook payload")
        return jsonify({"status": "ignored"}), 200

    logger.info("Webhook received")

    try:
        handle_event(data)

    except Exception:
        logger.exception("Webhook processing failed")

        # A non-2xx response allows Meta to retry the event.
        return jsonify({"status": "error"}), 500

    return jsonify({"status": "ok"}), 200
