
from dataclasses import dataclass
from .base import Message


@dataclass(frozen=True)
class ImageMessage(Message):
    image_url: str
    caption: str | None = None

    def __post_init__(self):
        if not isinstance(self.image_url, str) or not self.image_url.strip():
            raise ValueError("Image URL cannot be empty")

        if self.caption is not None and not isinstance(self.caption, str):
            raise TypeError("Caption must be a string or None")

    def to_payload(self) -> dict:
        payload = {
            "type": "image",
            "image_url": self.image_url,
        }

        if self.caption is not None:
            payload["caption"] = self.caption

        return payload
