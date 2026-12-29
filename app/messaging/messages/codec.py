from app.messaging.messages import TextMessage, ImageMessage
from app.messaging.messages.base import Message


def deserialize_message(payload: dict) -> Message:

    if not isinstance(payload, dict):
        raise TypeError("Message payload must be a dictionary")

    message_type = payload.get("type")

    if message_type == "text":
        return TextMessage(body=payload["body"])

    if message_type == "image":
        return ImageMessage(
            image_url=payload["image_url"],
            caption=payload.get("caption")
        )

    raise ValueError(f"Unsupported message type: {message_type}")
