from app.users.models import User, UserState
from app.users.repository import UserRepository


class UserManager:

    def __init__(self, repository: UserRepository):
        self.repository = repository

    def get_user(self, phone: str) -> User | None:
        return self.repository.get_by_phone(phone)

    def get_or_create(self, phone: str) -> User:
        user = self.repository.get_by_phone(phone)

        if user is not None:
            return user

        return self.repository.create(phone)

    def update_state(self, phone: str, state: UserState) -> bool:
        return self.repository.update_state(phone, state)

    def register_name(self, phone: str, name: str) -> bool:
        name = name.strip()

        if not name:
            raise ValueError("Name cannot be empty")

        return self.repository.update_name(phone, name)
