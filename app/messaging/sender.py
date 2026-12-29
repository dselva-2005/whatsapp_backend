from app.messaging.provider import WhatsAppProvider
from app.messaging.request import MessageRequest


class MessageSender:

    def __init__(self, provider: WhatsAppProvider):
        self._provider = provider

    def send(self, request: MessageRequest) -> dict:
        if not isinstance(request, MessageRequest):
            raise TypeError("Expected MessageRequest")

        return self._provider.send(request)
