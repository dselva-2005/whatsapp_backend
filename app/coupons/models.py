from dataclasses import dataclass
from enum import Enum


class CouponStatus(str, Enum):
    PENDING = "PENDING"
    QUEUED = "QUEUED"
    ACCEPTED = "ACCEPTED"
    SENT = "SENT"
    DELIVERED = "DELIVERED"
    READ = "READ"
    FAILED = "FAILED"
    REDEEMED = "REDEEMED"


class ReservationResult(str, Enum):
    CREATED = "CREATED"
    ALREADY_EXISTS = "ALREADY_EXISTS"
    NOT_FOUND = "NOT_FOUND"
    NOT_ELIGIBLE = "NOT_ELIGIBLE"
    QUOTA_REACHED = "QUOTA_REACHED"


@dataclass(frozen=True)
class Coupon:
    id: int
    phone: str
    status: CouponStatus
    image_path: str | None
    wamid: str | None
    created_at: str
    redeemed_at: str | None


@dataclass(frozen=True)
class CouponReservation:
    result: ReservationResult
    coupon: Coupon | None
