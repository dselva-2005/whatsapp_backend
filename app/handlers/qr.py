from flask import Blueprint, jsonify

from app.coupons.manager import CouponManager
from app.coupons.repository import CouponRepository


qr_bp = Blueprint("qr", __name__)

coupon_manager = CouponManager(CouponRepository())


@qr_bp.route("/api/qr/status/<phone>", methods=["GET"])
def qr_status(phone):
    coupon = coupon_manager.get_coupon(phone)

    if coupon is None:
        return jsonify({
            "status": "not_found",
            "can_redeem": False,
        }), 404

    can_redeem = coupon.status.value in {"DELIVERED", "READ"}

    return jsonify({
        "phone": coupon.phone,
        "coupon_id": coupon.id,
        "status": coupon.status.value.lower(),
        "can_redeem": can_redeem,
        "redeemed_at": coupon.redeemed_at,
    }), 200


@qr_bp.route("/api/qr/redeem/<phone>", methods=["POST"])
def qr_redeem(phone):
    result = coupon_manager.redeem(phone)

    if result == "NOT_FOUND":
        return jsonify({"status": "not_found"}), 404

    if result == "NOT_ELIGIBLE":
        return jsonify({"status": "not_eligible"}), 400

    if result == "ALREADY_REDEEMED":
        return jsonify({"status": "already_redeemed"}), 200

    return jsonify({"status": "redeemed"}), 200
