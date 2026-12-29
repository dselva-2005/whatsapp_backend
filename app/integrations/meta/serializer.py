from app.messaging.request import MessageRequest


class MetaSerializer:

    def serialize(self, request: MessageRequest) -> dict:
        message = request.message.to_payload()

        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": request.recipient,
            "type": message["type"]
        }

        if message["type"] == "text":
            payload["text"] = {
                "body": message["body"]
            }

        elif message["type"] == "image":
            image_payload = {
                "link": message["image_url"]
            }

            if message["caption"] is not None:
                image_payload["caption"] = message["caption"]

            payload["image"] = image_payload

        else:
            raise ValueError(
                f"Unsupported Meta message type: {message['type']}"
            )

        return payload
