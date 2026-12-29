from dataclasses import dataclass

from app.messaging.messages import Message


@dataclass(frozen=True)
class MessageRequest:
    recipient: str
    message: Message

    def __post_init__(self):
        if not isinstance(self.recipient, str):
            raise TypeError("recipient must be a string")

        if not self.recipient.strip():
            raise ValueError("Recipient cannot be empty")

        if not isinstance(self.message, Message):
            raise TypeError("message must be a Message instance")
