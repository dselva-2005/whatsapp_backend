from app.db import get_conn
from app.users.models import User, UserState


class UserRepository:

    @staticmethod
    def _to_model(row) -> User | None:
        if row is None:
            return None

        return User(
            phone=row["phone"],
            name=row["name"],
            state=UserState(row["registration_state"]),
            created_at=row["created_at"],
        )

    def get_by_phone(self, phone: str) -> User | None:
        with get_conn() as conn:
            row = conn.execute(
                """
                SELECT phone, name, registration_state, created_at
                FROM users
                WHERE phone = ?
                """,
                (phone,),
            ).fetchone()

            return self._to_model(row)

    def create(self, phone: str) -> User:
        with get_conn() as conn:
            conn.execute(
                """
                INSERT OR IGNORE INTO users (
                    phone,
                    name,
                    registration_state,
                    created_at
                )
                VALUES (?, NULL, ?, datetime('now'))
                """,
                (phone, UserState.START.value),
            )

            row = conn.execute(
                """
                SELECT phone, name, registration_state, created_at
                FROM users
                WHERE phone = ?
                """,
                (phone,),
            ).fetchone()

            return self._to_model(row)

    def update_state(self, phone: str, state: UserState) -> bool:
        with get_conn() as conn:
            cursor = conn.execute(
                """
                UPDATE users
                SET registration_state = ?
                WHERE phone = ?
                """,
                (state.value, phone),
            )

            return cursor.rowcount > 0

    def update_name(self, phone: str, name: str) -> bool:
        with get_conn() as conn:
            cursor = conn.execute(
                """
                UPDATE users
                SET name = ?,
                    registration_state = ?
                WHERE phone = ?
                """,
                (
                    name,
                    UserState.COMPLETED.value,
                    phone,
                ),
            )

            return cursor.rowcount > 0
