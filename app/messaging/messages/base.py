from abc import ABC, abstractmethod
from typing import Any


class Message(ABC):

    @abstractmethod
    def to_payload(self) -> dict[str, Any]:
        """Return a provider-independent message representation."""
        raise NotImplementedError
