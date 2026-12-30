from app.messaging.provider import WhatsAppProvider
from app.messaging.request import MessageRequest

from app.integrations.meta.client import MetaClient
from app.integrations.meta.serializer import MetaSerializer


class MetaProvider(WhatsAppProvider):

    def __init__(
        self,
        client: MetaClient,
        serializer: MetaSerializer
    ):
        self._client = client
        self._serializer = serializer

    def send(self, request: MessageRequest) -> dict:
        payload = self._serializer.serialize(request)

        return self._client.send_message(
            phone_number_id=request.phone_number_id,
            payload=payload,
        )
