from datetime import datetime, timezone

from app.coupons.models import (
    Coupon,
    CouponStatus,
    CouponReservation,
    ReservationResult,
)
from app.coupons.repository import CouponRepository


class CouponManager:

    def __init__(self, repository: CouponRepository):
        self.repository = repository

    def get_coupon(self, phone: str) -> Coupon | None:
        return self.repository.get_by_phone(phone)

    def reserve_coupon(self, phone: str) -> CouponReservation:
        return self.repository.reserve(phone)

    def save_image_path(self, phone: str, image_path: str) -> bool:
        if not image_path.strip():
            raise ValueError("Image path cannot be empty")

        coupon = self.get_coupon(phone)

        if coupon is None:
            return False

        if coupon.status not in {
            CouponStatus.PENDING,
            CouponStatus.FAILED,
        }:
            raise ValueError(
                f"Cannot update image for coupon in {coupon.status.value} state"
            )

        return self.repository.update_image_path(phone, image_path)

    def mark_queued(self, phone: str) -> bool:
        coupon = self.get_coupon(phone)

        if coupon is None:
            return False

        if coupon.status not in {
            CouponStatus.PENDING,
            CouponStatus.FAILED,
        }:
            raise ValueError(
                f"Cannot queue coupon in {coupon.status.value} state"
            )

        return self.repository.update_status(
            phone,
            CouponStatus.QUEUED,
        )

    def mark_accepted(self, phone: str, wamid: str) -> bool:
        if not wamid.strip():
            raise ValueError("WhatsApp message ID cannot be empty")

        coupon = self.get_coupon(phone)

        if coupon is None:
            return False

        if coupon.status != CouponStatus.QUEUED:
            raise ValueError(
                f"Cannot accept coupon in {coupon.status.value} state"
            )

        self.repository.update_wamid(phone, wamid)

        return self.repository.update_status(
            phone,
            CouponStatus.ACCEPTED,
        )

    def mark_failed(self, phone: str) -> bool:
        coupon = self.get_coupon(phone)

        if coupon is None:
            return False

        if coupon.status in {
            CouponStatus.DELIVERED,
            CouponStatus.READ,
            CouponStatus.REDEEMED,
        }:
            raise ValueError(
                f"Cannot fail coupon in {coupon.status.value} state"
            )

        return self.repository.update_status(
            phone,
            CouponStatus.FAILED,
        )

    def update_delivery_status(
        self,
        wamid: str,
        meta_status: str,
    ) -> bool:
        """
        Translate Meta's status values into our domain statuses.
        """
        status_mapping = {
            "sent": CouponStatus.SENT,
            "delivered": CouponStatus.DELIVERED,
            "read": CouponStatus.READ,
            "failed": CouponStatus.FAILED,
        }

        new_status = status_mapping.get(meta_status.lower())

        if new_status is None:
            return False

        coupon = self.repository.get_by_wamid(wamid)

        if coupon is None:
            return False

        # Don't allow delayed webhook events to undo redemption
        # or move a coupon backwards in its lifecycle.
        allowed_transitions = {
            CouponStatus.ACCEPTED: {
                CouponStatus.SENT,
                CouponStatus.DELIVERED,
                CouponStatus.READ,
                CouponStatus.FAILED,
            },
            CouponStatus.SENT: {
                CouponStatus.DELIVERED,
                CouponStatus.READ,
                CouponStatus.FAILED,
            },
            CouponStatus.DELIVERED: {
                CouponStatus.READ,
            },
        }

        if new_status not in allowed_transitions.get(coupon.status, set()):
            return False

        return self.repository.update_status_by_wamid(
            wamid,
            new_status,
        )

    def redeem(self, phone: str) -> str:
        redeemed_at = datetime.now(timezone.utc).isoformat()

        return self.repository.redeem(phone, redeemed_at)

    def get_quota(self) -> tuple[int, int]:
        return self.repository.get_quota()

    def update_quota(self, value: int):
        if value < 0:
            raise ValueError("Quota cannot be negative")

        self.repository.update_max_quota(value)
