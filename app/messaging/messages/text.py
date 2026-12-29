from dataclasses import dataclass
from .base import Message


@dataclass(frozen=True)
class TextMessage(Message):
    body: str

    def __post_init__(self):
        if not isinstance(self.body, str) or not self.body.strip():
            raise ValueError("Text message cannot be empty")

    def to_payload(self) -> dict:
        return {
            "type": "text",
            "body": self.body
        }
