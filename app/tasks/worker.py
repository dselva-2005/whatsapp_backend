
import logging

import redis

from app.config import Config
from app.messaging.queue.serializer import QueueSerializer
from app.messaging.sender import MessageSender
from app.messaging.messages.image import ImageMessage

from app.integrations.meta.client import MetaClient
from app.integrations.meta.provider import MetaProvider
from app.integrations.meta.serializer import MetaSerializer

from app.coupons.manager import CouponManager
from app.coupons.repository import CouponRepository


QUEUE = "whatsapp_tasks"

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logger = logging.getLogger("whatsapp_worker")


def create_message_sender() -> MessageSender:
    """Construct the message delivery dependency chain."""

    client = MetaClient(
        phone_number_id=Config.META_PHONE_NUMBER_ID,
        access_token=Config.META_ACCESS_TOKEN,
        api_version=Config.META_API_VERSION,
    )

    provider = MetaProvider(
        client=client,
        serializer=MetaSerializer(),
    )

    return MessageSender(provider)


def extract_wamid(response: dict) -> str:
    """Extract the WhatsApp message ID from Meta's response."""

    try:
        wamid = response["messages"][0]["id"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError(
            f"Invalid Meta response: missing message ID: {response}"
        ) from exc

    if not isinstance(wamid, str) or not wamid:
        raise ValueError("Meta returned an invalid message ID")

    return wamid


class WhatsAppWorker:

    def __init__(
        self,
        redis_client,
        queue_serializer: QueueSerializer,
        message_sender: MessageSender,
        coupon_manager: CouponManager,
    ):
        self.redis = redis_client
        self.queue_serializer = queue_serializer
        self.message_sender = message_sender
        self.coupon_manager = coupon_manager

    def process_task(self, raw: str) -> None:
        """Deserialize and deliver one queued message."""

        try:
            request = self.queue_serializer.deserialize(raw)
        except (ValueError, TypeError, KeyError) as exc:
            logger.error("Invalid queue payload: %s | %s", raw, exc)
            return

        recipient = request.recipient
        is_coupon_image = isinstance(request.message, ImageMessage)

        logger.info("Sending message to recipient: %s", recipient)

        try:
            response = self.message_sender.send(request)

        except Exception:
            logger.exception(
                "Message delivery failed for recipient: %s",
                recipient,
            )

            if is_coupon_image:
                try:
                    self.coupon_manager.mark_failed(recipient)
                except Exception:
                    logger.exception(
                        "Could not mark coupon as FAILED for %s",
                        recipient,
                    )

            return

        logger.info("Meta accepted message: %s", response)

        if not is_coupon_image:
            return

        try:
            wamid = extract_wamid(response)
            self.coupon_manager.mark_accepted(recipient, wamid)

            logger.info(
                "Coupon accepted by Meta. Recipient: %s, WAMID: %s",
                recipient,
                wamid,
            )

        except Exception:
            logger.exception(
                "Message was accepted, but coupon acceptance "
                "could not be persisted for recipient: %s",
                recipient,
            )

    def run(self) -> None:
        logger.info("WhatsApp worker started. Waiting for tasks...")

        while True:
            try:
                result = self.redis.blpop(QUEUE, timeout=0)

                if result is None:
                    continue

                _, raw = result
                self.process_task(raw)

            except redis.RedisError:
                logger.exception("Redis connection error")

            except Exception:
                logger.exception("Unexpected worker error")


def create_worker() -> WhatsAppWorker:

    redis_client = redis.Redis(
        host=Config.REDIS_HOST,
        port=Config.REDIS_PORT,
        decode_responses=True,
    )

    return WhatsAppWorker(
        redis_client=redis_client,
        queue_serializer=QueueSerializer(),
        message_sender=create_message_sender(),
        coupon_manager=CouponManager(CouponRepository()),
    )


def run():
    worker = create_worker()

    try:
        worker.run()
    except KeyboardInterrupt:
        logger.info("WhatsApp worker shutting down.")


if __name__ == "__main__":
    run()
