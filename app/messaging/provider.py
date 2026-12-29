from abc import ABC, abstractmethod

from app.messaging.request import MessageRequest


class WhatsAppProvider(ABC):

    @abstractmethod
    def send(self, request: MessageRequest) -> dict:
        """Deliver a message through a WhatsApp provider."""
        raise NotImplementedError
