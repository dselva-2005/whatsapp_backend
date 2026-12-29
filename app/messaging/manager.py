from app.messaging.messages import (
    Message,
    TextMessage,
    ImageMessage
)


class MessageManager:

    def create_text(self, body: str) -> Message:
        return TextMessage(body=body)

    def create_image(
        self,
        image_url: str,
        caption: str | None = None
    ) -> Message:
        return ImageMessage(
            image_url=image_url,
            caption=caption
        )
