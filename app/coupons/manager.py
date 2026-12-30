
from datetime import datetime, timezone

from app.coupons.models import (
    Coupon,
    CouponStatus,
    CouponReservation,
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
        allowed_from = {
            CouponStatus.PENDING,
            CouponStatus.FAILED,
        }

        updated = self.repository.transition_status(
            phone,
            CouponStatus.QUEUED,
            allowed_from,
        )

        if updated:
            return True

        coupon = self.get_coupon(phone)

        if coupon is None:
            return False

        raise ValueError(
            f"Cannot queue coupon in {coupon.status.value} state"
        )

    def mark_accepted(self, phone: str, wamid: str) -> bool:
        if not wamid.strip():
            raise ValueError("WhatsApp message ID cannot be empty")

        updated = self.repository.accept(phone, wamid)

        if updated:
            return True

        coupon = self.get_coupon(phone)

        if coupon is None:
            return False

        raise ValueError(
            f"Cannot accept coupon in {coupon.status.value} state"
        )

    def mark_failed(self, phone: str) -> bool:
        terminal_statuses = {
            CouponStatus.DELIVERED,
            CouponStatus.READ,
            CouponStatus.REDEEMED,
        }

        allowed_from = set(CouponStatus) - terminal_statuses

        updated = self.repository.transition_status(
            phone,
            CouponStatus.FAILED,
            allowed_from,
        )

        if updated:
            return True

        coupon = self.get_coupon(phone)

        if coupon is None:
            return False

        if coupon.status in terminal_statuses:
            raise ValueError(
                f"Cannot fail coupon in {coupon.status.value} state"
            )

        return False

    def update_delivery_status(
        self,
        wamid: str,
        meta_status: str,
    ) -> bool:
        """
        Translate Meta's status values into domain statuses
        and perform an atomic state transition.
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

        allowed_from = {
            current_status
            for current_status, transitions in allowed_transitions.items()
            if new_status in transitions
        }

        return self.repository.transition_status_by_wamid(
            wamid,
            new_status,
            allowed_from,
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
