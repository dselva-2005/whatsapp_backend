from dataclasses import dataclass
from enum import Enum


class UserState(str, Enum):
    START = "START"
    ASKED_NAME = "ASKED_NAME"
    COMPLETED = "COMPLETED"


@dataclass(frozen=True)
class User:
    phone: str
    name: str | None
    state: UserState
    created_at: str
