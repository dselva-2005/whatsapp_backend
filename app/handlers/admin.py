from flask import Blueprint, render_template, request, redirect, url_for

from app.coupons.manager import CouponManager
from app.coupons.repository import CouponRepository


admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

coupon_manager = CouponManager(CouponRepository())


@admin_bp.route("/quota", methods=["GET", "POST"])
def quota():
    if request.method == "POST":
        raw_quota = request.form.get("quota", "").strip()

        if raw_quota.isdigit():
            coupon_manager.update_quota(int(raw_quota))

        return redirect(url_for("admin.quota"))

    max_images, reserved_images = coupon_manager.get_quota()

    return render_template(
        "admin.html",
        max_images=max_images,
        reserved_images=reserved_images,
    )
