from dataclasses import dataclass
from .base import Message


@dataclass(frozen=True)
class TextMessage(Message):
    body: str

    def __post_init__(self):
        if not isinstance(self.body, str):
            raise TypeError("Text message body must be a string")

        if not self.body.strip():
            raise ValueError("Text message cannot be empty")

        object.__setattr__(self, "body", self.body.strip())

    def to_payload(self) -> dict:
        return {
            "type": "text",
            "body": self.body
        }
