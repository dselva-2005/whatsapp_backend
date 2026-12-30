import sqlite3
from pathlib import Path
from contextlib import contextmanager
from datetime import datetime, timezone


# Keep the existing database location. Do not move this without
# checking the Docker volume and the current working directory.
DB_PATH = Path("/app/data/quota.db")

def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


@contextmanager
def get_conn():
    """Provide a SQLite connection."""
    conn = sqlite3.connect(
        DB_PATH,
        timeout=30,
        isolation_level=None,
    )
    conn.row_factory = sqlite3.Row

    try:
        yield conn
    finally:
        conn.close()


def _table_exists(conn, table_name: str) -> bool:
    row = conn.execute(
        """
        SELECT 1
        FROM sqlite_master
        WHERE type = 'table' AND name = ?
        """,
        (table_name,),
    ).fetchone()

    return row is not None


def _get_columns(conn, table_name: str) -> set[str]:
    return {
        row["name"]
        for row in conn.execute(f"PRAGMA table_info({table_name})")
    }


def init_db():
    """
    Initialize the new schema and migrate the previous schema.

    Existing quota, users, and sent_users data are preserved.
    """
    with get_conn() as conn:
        # WAL is a database-level setting. Set it before the transaction.
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA foreign_keys=ON")

        conn.execute("BEGIN IMMEDIATE")

        try:
            # -------------------------------------------------
            # 1. Quota
            # -------------------------------------------------
            if not _table_exists(conn, "quota"):
                conn.execute(
                    """
                    CREATE TABLE quota (
                        id INTEGER PRIMARY KEY CHECK (id = 1),
                        max_images INTEGER NOT NULL,
                        reserved_images INTEGER NOT NULL DEFAULT 0
                    )
                    """
                )

                conn.execute(
                    """
                    INSERT INTO quota (id, max_images, reserved_images)
                    VALUES (1, 100, 0)
                    """
                )
            else:
                columns = _get_columns(conn, "quota")

                # Migrate the old sent_images counter.
                if "reserved_images" not in columns:
                    conn.execute(
                        """
                        ALTER TABLE quota
                        ADD COLUMN reserved_images INTEGER NOT NULL DEFAULT 0
                        """
                    )

                    if "sent_images" in columns:
                        conn.execute(
                            """
                            UPDATE quota
                            SET reserved_images = sent_images
                            WHERE id = 1
                            """
                        )

                # Ensure the singleton quota row exists.
                conn.execute(
                    """
                    INSERT OR IGNORE INTO quota
                        (id, max_images, reserved_images)
                    VALUES (1, 100, 0)
                    """
                )

            # -------------------------------------------------
            # 2. Users
            # -------------------------------------------------
            if not _table_exists(conn, "users"):
                conn.execute(
                    """
                    CREATE TABLE users (
                        phone TEXT PRIMARY KEY,
                        name TEXT,
                        registration_state TEXT NOT NULL,
                        created_at TEXT NOT NULL
                    )
                    """
                )

            else:
                columns = _get_columns(conn, "users")

                # Migrate the old users.state schema.
                if "registration_state" not in columns:
                    conn.execute(
                        """
                        ALTER TABLE users
                        RENAME TO users_legacy
                        """
                    )

                    conn.execute(
                        """
                        CREATE TABLE users (
                            phone TEXT PRIMARY KEY,
                            name TEXT,
                            registration_state TEXT NOT NULL,
                            created_at TEXT NOT NULL
                        )
                        """
                    )

                    conn.execute(
                        """
                        INSERT INTO users (
                            phone,
                            name,
                            registration_state,
                            created_at
                        )
                        SELECT
                            phone,
                            name,
                            CASE
                                WHEN state = 'REDEEMED' THEN 'COMPLETED'
                                ELSE state
                            END,
                            ?
                        FROM users_legacy
                        """,
                        (utc_now(),),
                    )

                    conn.execute("DROP TABLE users_legacy")

            # -------------------------------------------------
            # 3. Coupons
            # -------------------------------------------------
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS coupons (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    phone TEXT NOT NULL UNIQUE,
                    status TEXT NOT NULL,
                    image_path TEXT,
                    wamid TEXT UNIQUE,
                    created_at TEXT NOT NULL,
                    redeemed_at TEXT,
                    FOREIGN KEY (phone) REFERENCES users(phone)
                )
                """
            )

            # Migrate previously received coupons.
            # A record in sent_users means the coupon was previously
            # marked as sent by the old application.
            if _table_exists(conn, "sent_users"):
                conn.execute(
                    """
                    INSERT OR IGNORE INTO coupons (
                        phone,
                        status,
                        created_at
                    )
                    SELECT
                        sent_users.phone,
                        CASE
                            WHEN users.state = 'REDEEMED'
                                THEN 'REDEEMED'
                            ELSE 'DELIVERED'
                        END,
                        ?
                    FROM sent_users
                    LEFT JOIN users
                        ON users.phone = sent_users.phone
                    """,
                    (utc_now(),),
                )

            # Also migrate redeemed users even if sent_users is missing
            # or their phone was not present in it.
            if _table_exists(conn, "users"):
                legacy_columns = _get_columns(conn, "users")

                if "state" in legacy_columns and "redeemed_at" in legacy_columns:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO coupons (
                            phone,
                            status,
                            created_at,
                            redeemed_at
                        )
                        SELECT
                            phone,
                            'REDEEMED',
                            ?,
                            redeemed_at
                        FROM users
                        WHERE state = 'REDEEMED'
                        """,
                        (utc_now(),),
                    )

            # -------------------------------------------------
            # 4. Meta webhook idempotency
            # -------------------------------------------------
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS processed_messages (
                    message_id TEXT PRIMARY KEY,
                    status TEXT NOT NULL,
                    processed_at TEXT NOT NULL
                )
                """
            )

            conn.commit()

        except Exception:
            conn.rollback()
            raise


# =============================================================
# USER OPERATIONS
# =============================================================

def get_user(phone: str):
    """
    Return a user as a dictionary, or None if the user does not exist.
    """
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT phone, name, registration_state, created_at
            FROM users
            WHERE phone = ?
            """,
            (phone,),
        ).fetchone()

        return dict(row) if row else None


def create_user(phone: str, state: str = "START"):
    """
    Create a user if they do not already exist.
    Existing user information is not overwritten.
    """
    with get_conn() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO users (
                phone,
                name,
                registration_state,
                created_at
            )
            VALUES (?, NULL, ?, ?)
            """,
            (phone, state, utc_now()),
        )


def update_user_state(phone: str, state: str):
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE users
            SET registration_state = ?
            WHERE phone = ?
            """,
            (state, phone),
        )


def update_user_name(phone: str, name: str):
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE users
            SET name = ?,
                registration_state = 'COMPLETED'
            WHERE phone = ?
            """,
            (name, phone),
        )


# =============================================================
# QUOTA OPERATIONS
# =============================================================

def get_quota():
    """Return (max_images, reserved_images)."""
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT max_images, reserved_images
            FROM quota
            WHERE id = 1
            """
        ).fetchone()

        return tuple(row) if row else None


def update_max_quota(value: int):
    if value < 0:
        raise ValueError("Quota cannot be negative")

    with get_conn() as conn:
        conn.execute(
            """
            UPDATE quota
            SET max_images = ?
            WHERE id = 1
            """,
            (value,),
        )


def can_reserve_coupon() -> bool:
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT max_images, reserved_images
            FROM quota
            WHERE id = 1
            """
        ).fetchone()

        return bool(row and row["reserved_images"] < row["max_images"])


# =============================================================
# COUPON OPERATIONS
# =============================================================

def get_coupon(phone: str):
    with get_conn() as conn:
        row = conn.execute(
            """
            SELECT
                id,
                phone,
                status,
                image_path,
                wamid,
                created_at,
                redeemed_at
            FROM coupons
            WHERE phone = ?
            """,
            (phone,),
        ).fetchone()

        return dict(row) if row else None


def reserve_coupon(phone: str) -> str:
    """
    Atomically reserve one coupon for a user.

    Returns:
        CREATED       - coupon created and quota reserved
        ALREADY_EXISTS - this user already has a coupon
        NOT_ELIGIBLE  - user is not registered as COMPLETED
        QUOTA_REACHED - no quota remaining
        NOT_FOUND     - user does not exist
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

            if not user:
                conn.rollback()
                return "NOT_FOUND"

            if user["registration_state"] != "COMPLETED":
                conn.rollback()
                return "NOT_ELIGIBLE"

            existing = conn.execute(
                """
                SELECT 1 FROM coupons WHERE phone = ?
                """,
                (phone,),
            ).fetchone()

            if existing:
                conn.rollback()
                return "ALREADY_EXISTS"

            quota = conn.execute(
                """
                SELECT max_images, reserved_images
                FROM quota
                WHERE id = 1
                """
            ).fetchone()

            if not quota or quota["reserved_images"] >= quota["max_images"]:
                conn.rollback()
                return "QUOTA_REACHED"

            conn.execute(
                """
                INSERT INTO coupons (
                    phone,
                    status,
                    created_at
                )
                VALUES (?, 'PENDING', ?)
                """,
                (phone, utc_now()),
            )

            conn.execute(
                """
                UPDATE quota
                SET reserved_images = reserved_images + 1
                WHERE id = 1
                """
            )

            conn.commit()
            return "CREATED"

        except Exception:
            conn.rollback()
            raise


def update_coupon(
    phone: str,
    status: str,
    image_path: str | None = None,
    wamid: str | None = None,
):
    """
    Update the lifecycle of an existing coupon.

    Example statuses:
    PENDING, QUEUED, ACCEPTED, DELIVERED, FAILED, REDEEMED
    """
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE coupons
            SET
                status = ?,
                image_path = COALESCE(?, image_path),
                wamid = COALESCE(?, wamid)
            WHERE phone = ?
            """,
            (status, image_path, wamid, phone),
        )


def redeem_coupon(phone: str) -> str:
    with get_conn() as conn:
        conn.execute("BEGIN IMMEDIATE")

        try:
            coupon = conn.execute(
                """
                SELECT status
                FROM coupons
                WHERE phone = ?
                """,
                (phone,),
            ).fetchone()

            if not coupon:
                conn.rollback()
                return "NOT_FOUND"

            if coupon["status"] == "REDEEMED":
                conn.rollback()
                return "ALREADY_REDEEMED"

            if coupon["status"] != "DELIVERED":
                conn.rollback()
                return "NOT_ELIGIBLE"

            conn.execute(
                """
                UPDATE coupons
                SET status = 'REDEEMED',
                    redeemed_at = ?
                WHERE phone = ?
                """,
                (utc_now(), phone),
            )

            conn.commit()
            return "REDEEMED"

        except Exception:
            conn.rollback()
            raise


# =============================================================
# WEBHOOK IDEMPOTENCY
# =============================================================

def claim_message(message_id: str) -> bool:
    """
    Claim a Meta message ID before processing it.

    True means this invocation claimed the message.
    False means it was already claimed or processed.
    """
    with get_conn() as conn:
        cursor = conn.execute(
            """
            INSERT OR IGNORE INTO processed_messages (
                message_id,
                status,
                processed_at
            )
            VALUES (?, 'PROCESSING', ?)
            """,
            (message_id, utc_now()),
        )

        return cursor.rowcount == 1


def complete_message(message_id: str):
    with get_conn() as conn:
        conn.execute(
            """
            UPDATE processed_messages
            SET status = 'PROCESSED',
                processed_at = ?
            WHERE message_id = ?
            """,
            (utc_now(), message_id),
        )


def release_message(message_id: str):
    """
    Release a failed message so Meta's retry can be processed.
    Call this when handling raises an exception.
    """
    with get_conn() as conn:
        conn.execute(
            """
            DELETE FROM processed_messages
            WHERE message_id = ?
              AND status = 'PROCESSING'
            """,
            (message_id,),
        )
