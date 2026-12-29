from dataclasses import dataclass
from .base import Message


@dataclass(frozen=True)
class ImageMessage(Message):
    image_url: str
    caption: str | None = None

    def __post_init__(self):
        if not isinstance(self.image_url, str):
            raise TypeError("Image URL must be a string")

        if not self.image_url.strip():
            raise ValueError("Image URL cannot be empty")

        if self.caption is not None and not isinstance(self.caption, str):
            raise TypeError("Image caption must be a string or None")

        object.__setattr__(self, "image_url", self.image_url.strip())
