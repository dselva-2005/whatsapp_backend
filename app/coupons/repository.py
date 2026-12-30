
from app.db import get_conn
from app.coupons.models import (
    Coupon,
    CouponStatus,
    CouponReservation,
    ReservationResult,
)


class CouponRepository:

    @staticmethod
    def _to_model(row) -> Coupon | None:
        if row is None:
            return None

        return Coupon(
            id=row["id"],
            phone=row["phone"],
            status=CouponStatus(row["status"]),
            image_path=row["image_path"],
            wamid=row["wamid"],
            created_at=row["created_at"],
            redeemed_at=row["redeemed_at"],
        )

    def get_by_phone(self, phone: str) -> Coupon | None:
        with get_conn() as conn:
            row = conn.execute(
                """
                SELECT *
                FROM coupons
                WHERE phone = ?
                """,
                (phone,),
            ).fetchone()

            return self._to_model(row)

    def get_by_wamid(self, wamid: str) -> Coupon | None:
        with get_conn() as conn:
            row = conn.execute(
                """
                SELECT *
                FROM coupons
                WHERE wamid = ?
                """,
                (wamid,),
            ).fetchone()

            return self._to_model(row)

    def reserve(self, phone: str) -> CouponReservation:
        """
        Atomically check eligibility, check duplicate issuance,
        reserve quota, and create a coupon.
        """
        with get_conn() as conn:
            conn.execute("BEGIN IMMEDIATE")

            try:
                user = conn.execute(
                    """
                    SELECT registration_state
                    FROM users
                    WHERE phone = ?
                    """,
                    (phone,),
                ).fetchone()

                if user is None:
                    conn.rollback()
                    return CouponReservation(
                        ReservationResult.NOT_FOUND, None
                    )

                if user["registration_state"] != "COMPLETED":
                    conn.rollback()
                    return CouponReservation(
                        ReservationResult.NOT_ELIGIBLE, None
                    )

                existing = conn.execute(
                    """
                    SELECT *
                    FROM coupons
                    WHERE phone = ?
                    """,
                    (phone,),
                ).fetchone()

                if existing is not None:
                    conn.rollback()
                    return CouponReservation(
                        ReservationResult.ALREADY_EXISTS,
                        self._to_model(existing),
                    )

                quota = conn.execute(
                    """
                    SELECT max_images, reserved_images
                    FROM quota
                    WHERE id = 1
                    """
                ).fetchone()

                if quota is None:
                    raise RuntimeError("Quota configuration is missing")

                if quota["reserved_images"] >= quota["max_images"]:
                    conn.rollback()
                    return CouponReservation(
                        ReservationResult.QUOTA_REACHED, None
                    )

                cursor = conn.execute(
                    """
                    INSERT INTO coupons (
                        phone,
                        status,
                        created_at
                    )
                    VALUES (?, ?, datetime('now'))
                    """,
                    (phone, CouponStatus.PENDING.value),
                )

                conn.execute(
                    """
                    UPDATE quota
                    SET reserved_images = reserved_images + 1
                    WHERE id = 1
                    """
                )

                row = conn.execute(
                    """
                    SELECT *
                    FROM coupons
                    WHERE id = ?
                    """,
                    (cursor.lastrowid,),
                ).fetchone()

                conn.commit()

                return CouponReservation(
                    ReservationResult.CREATED,
                    self._to_model(row),
                )

            except Exception:
                conn.rollback()
                raise

    def transition_status(
        self,
        phone: str,
        status: CouponStatus,
        allowed_from: set[CouponStatus],
    ) -> bool:
        """
        Atomically transition a coupon only if its current
        status is in allowed_from.
        """
        if not allowed_from:
            return False

        placeholders = ", ".join("?" for _ in allowed_from)

        values = [status.value, phone]
        values.extend(item.value for item in allowed_from)

        with get_conn() as conn:
            cursor = conn.execute(
                f"""
                UPDATE coupons
                SET status = ?
                WHERE phone = ?
                AND status IN ({placeholders})
                """,
                values,
            )

            return cursor.rowcount > 0

    def accept(
        self,
        phone: str,
        wamid: str,
    ) -> bool:
        """
        Atomically save the WAMID and transition QUEUED -> ACCEPTED.
        """
        with get_conn() as conn:
            cursor = conn.execute(
                """
                UPDATE coupons
                SET wamid = ?,
                    status = ?
                WHERE phone = ?
                AND status = ?
                """,
                (
                    wamid,
                    CouponStatus.ACCEPTED.value,
                    phone,
                    CouponStatus.QUEUED.value,
                ),
            )

            return cursor.rowcount > 0

    def transition_status_by_wamid(
        self,
        wamid: str,
        status: CouponStatus,
        allowed_from: set[CouponStatus],
    ) -> bool:
        """
        Atomically transition a coupon using its WhatsApp message ID.
        """
        if not allowed_from:
            return False

        placeholders = ", ".join("?" for _ in allowed_from)

        values = [status.value, wamid]
        values.extend(item.value for item in allowed_from)

        with get_conn() as conn:
            cursor = conn.execute(
                f"""
                UPDATE coupons
                SET status = ?
                WHERE wamid = ?
                AND status IN ({placeholders})
                """,
                values,
            )

            return cursor.rowcount > 0

    def update_image_path(self, phone: str, image_path: str) -> bool:
        with get_conn() as conn:
            cursor = conn.execute(
                """
                UPDATE coupons
                SET image_path = ?
                WHERE phone = ?
                """,
                (image_path, phone),
            )

            return cursor.rowcount > 0

    def redeem(self, phone: str, redeemed_at: str) -> str:
        """
        Redeem only a delivered/read coupon.
        The transaction prevents two simultaneous redemptions.
        """
        with get_conn() as conn:
            conn.execute("BEGIN IMMEDIATE")

            try:
                row = conn.execute(
                    """
                    SELECT status
                    FROM coupons
                    WHERE phone = ?
                    """,
                    (phone,),
                ).fetchone()

                if row is None:
                    conn.rollback()
                    return "NOT_FOUND"

                if row["status"] == CouponStatus.REDEEMED.value:
                    conn.rollback()
                    return "ALREADY_REDEEMED"

                eligible_statuses = {
                    CouponStatus.DELIVERED.value,
                    CouponStatus.READ.value,
                }

                if row["status"] not in eligible_statuses:
                    conn.rollback()
                    return "NOT_ELIGIBLE"

                conn.execute(
                    """
                    UPDATE coupons
                    SET status = ?,
                        redeemed_at = ?
                    WHERE phone = ?
                    """,
                    (
                        CouponStatus.REDEEMED.value,
                        redeemed_at,
                        phone,
                    ),
                )

                conn.commit()
                return "REDEEMED"

            except Exception:
                conn.rollback()
                raise

    def get_quota(self) -> tuple[int, int]:
        with get_conn() as conn:
            row = conn.execute(
                """
                SELECT max_images, reserved_images
                FROM quota
                WHERE id = 1
                """
            ).fetchone()

            if row is None:
                raise RuntimeError("Quota configuration is missing")

            return row["max_images"], row["reserved_images"]

    def update_max_quota(self, value: int):
        with get_conn() as conn:
            conn.execute(
                """
                UPDATE quota
                SET max_images = ?
                WHERE id = 1
                """,
                (value,),
            )
