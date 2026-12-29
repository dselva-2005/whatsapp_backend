
import logging
import redis

from app.config import Config
from app.messaging.queue.serializer import QueueSerializer
from app.messaging.sender import MessageSender
from app.integrations.meta.client import MetaClient
from app.integrations.meta.provider import MetaProvider
from app.integrations.meta.serializer import MetaSerializer


QUEUE = "whatsapp_tasks"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("whatsapp_worker")


def create_message_sender() -> MessageSender:
    """Build the delivery dependency chain."""

    client = MetaClient(
        phone_number_id=Config.META_PHONE_NUMBER_ID,
        access_token=Config.META_ACCESS_TOKEN,
        api_version=Config.META_API_VERSION,
    )

    serializer = MetaSerializer()

    provider = MetaProvider(
        client=client,
        serializer=serializer,
    )

    return MessageSender(provider)


def run():
    redis_client = redis.Redis(
        host=Config.REDIS_HOST,
        port=Config.REDIS_PORT,
        decode_responses=True,
    )

    queue_serializer = QueueSerializer()
    message_sender = create_message_sender()

    logger.info("WhatsApp worker started. Waiting for tasks...")

    while True:
        try:
            result = redis_client.blpop(QUEUE, timeout=0)

            if result is None:
                continue

            _, raw = result

            try:
                message_request = queue_serializer.deserialize(raw)
            except (ValueError, TypeError, KeyError) as exc:
                logger.error("Invalid queue payload: %s | Error: %s", raw, exc)
                continue

            logger.info(
                "Processing message request for recipient: %s",
                message_request.recipient,
            )

            response = message_sender.send(message_request)

            logger.info(
                "Meta accepted message request: %s",
                response,
            )

        except Exception:
            logger.exception("Error while processing WhatsApp task")


if __name__ == "__main__":
    run()
