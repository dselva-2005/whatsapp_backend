import json

from app.messaging.request import MessageRequest
from app.messaging.messages.codec import deserialize_message


class QueueSerializer:

    VERSION = 2

    def serialize(self, request: MessageRequest) -> str:
        payload = {
            "version": self.VERSION,
            "recipient": request.recipient,
            "phone_number_id": request.phone_number_id,
            "message": request.message.to_payload()
        }

        return json.dumps(payload)

    def deserialize(self, raw: str) -> MessageRequest:
        payload = json.loads(raw)

        if not isinstance(payload, dict):
            raise ValueError("Queue payload must be a JSON object")

        if payload.get("version") != self.VERSION:
            raise ValueError("Unsupported queue payload version")

        if not isinstance(payload.get("message"), dict):
            raise ValueError("Invalid message payload")

        message = deserialize_message(payload["message"])

        return MessageRequest(
            recipient=payload["recipient"],
            message=message,
            phone_number_id=payload["phone_number_id"]
        )
