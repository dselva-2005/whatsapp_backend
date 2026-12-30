
import logging
import signal
import socket
import uuid

import redis

from app.config import Config
from app.messaging.queue.serializer import QueueSerializer
from app.messaging.sender import MessageSender
from app.messaging.messages.image import ImageMessage

from app.integrations.meta.client import MetaClient
from app.integrations.meta.provider import MetaProvider
from app.integrations.meta.serializer import MetaSerializer

from app.coupons.manager import CouponManager
from app.coupons.repository import CouponRepository


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

logger = logging.getLogger("whatsapp_worker")

shutdown_requested = False


def handle_shutdown(signum, frame):
    global shutdown_requested

    logger.info("Shutdown signal received: %s", signum)
    shutdown_requested = True


def create_message_sender() -> MessageSender:
    client = MetaClient(
        access_token=Config.META_ACCESS_TOKEN,
        api_version=Config.META_API_VERSION,
    )

    provider = MetaProvider(
        client=client,
        serializer=MetaSerializer(),
    )

    return MessageSender(provider)


def extract_wamid(response: dict) -> str:
    try:
        wamid = response["messages"][0]["id"]
    except (KeyError, IndexError, TypeError) as exc:
        raise ValueError(
            "Invalid Meta response: missing message ID"
        ) from exc

    if not isinstance(wamid, str) or not wamid:
        raise ValueError("Meta returned an invalid message ID")

    return wamid


class WhatsAppWorker:

    def __init__(
        self,
        redis_client,
        queue_serializer: QueueSerializer,
        message_sender: MessageSender,
        coupon_manager: CouponManager,
        consumer_name: str,
    ):
        self.redis = redis_client
        self.queue_serializer = queue_serializer
        self.message_sender = message_sender
        self.coupon_manager = coupon_manager
        self.consumer_name = consumer_name

    def initialize_consumer_group(self):
        try:
            self.redis.xgroup_create(
                name=Config.REDIS_STREAM,
                groupname=Config.REDIS_CONSUMER_GROUP,
                id="0-0",
                mkstream=True,
            )

            logger.info(
                "Created consumer group: %s",
                Config.REDIS_CONSUMER_GROUP,
            )

        except redis.ResponseError as exc:
            if "BUSYGROUP" not in str(exc):
                raise

            logger.info(
                "Consumer group already exists: %s",
                Config.REDIS_CONSUMER_GROUP,
            )

    def process_task(self, raw: str) -> None:
        try:
            request = self.queue_serializer.deserialize(raw)

        except (ValueError, TypeError, KeyError) as exc:
            logger.error("Invalid queue payload: %s | %s", raw, exc)
            return

        recipient = request.recipient
        is_coupon_image = isinstance(request.message, ImageMessage)

        logger.info(
            "Processing message | recipient=%s | consumer=%s",
            recipient,
            self.consumer_name,
        )

        try:
            response = self.message_sender.send(request)

        except Exception:
            logger.exception(
                "Message delivery failed | recipient=%s",
                recipient,
            )

            if is_coupon_image:
                try:
                    self.coupon_manager.mark_failed(recipient)
                except Exception:
                    logger.exception(
                        "Could not mark coupon as FAILED | recipient=%s",
                        recipient,
                    )

            return

        logger.info(
            "Meta accepted message | recipient=%s | response=%s",
            recipient,
            response,
        )

        if not is_coupon_image:
            return

        try:
            wamid = extract_wamid(response)

            self.coupon_manager.mark_accepted(
                recipient,
                wamid,
            )

            logger.info(
                "Coupon accepted | recipient=%s | wamid=%s",
                recipient,
                wamid,
            )

        except Exception:
            logger.exception(
                "Meta accepted coupon, but database update failed | recipient=%s",
                recipient,
            )

    def acknowledge(self, message_id: str):
        self.redis.xack(
            Config.REDIS_STREAM,
            Config.REDIS_CONSUMER_GROUP,
            message_id,
        )

    def run(self):
        global shutdown_requested

        self.initialize_consumer_group()

        logger.info(
            "Worker started | consumer=%s | stream=%s | group=%s",
            self.consumer_name,
            Config.REDIS_STREAM,
            Config.REDIS_CONSUMER_GROUP,
        )

        while not shutdown_requested:
            try:
                batches = self.redis.xreadgroup(
                    groupname=Config.REDIS_CONSUMER_GROUP,
                    consumername=self.consumer_name,
                    streams={Config.REDIS_STREAM: ">"},
                    count=Config.REDIS_BATCH_SIZE,
                    block=Config.REDIS_BLOCK_MS,
                )

                for _, messages in batches:
                    for message_id, fields in messages:
                        if shutdown_requested:
                            break

                        raw = fields.get("payload")

                        try:
                            if raw is None:
                                logger.error(
                                    "Stream entry missing payload | id=%s",
                                    message_id,
                                )
                            else:
                                self.process_task(raw)

                        except Exception:
                            logger.exception(
                                "Unexpected processing error | id=%s",
                                message_id,
                            )

                        finally:
                            try:
                                self.acknowledge(message_id)

                                logger.debug(
                                    "Message acknowledged | id=%s",
                                    message_id,
                                )

                            except redis.RedisError:
                                logger.exception(
                                    "Could not acknowledge message | id=%s",
                                    message_id,
                                )

            except redis.RedisError:
                logger.exception("Redis connection error")

            except Exception:
                logger.exception("Unexpected worker error")

        logger.info(
            "Worker stopped | consumer=%s",
            self.consumer_name,
        )


def create_worker() -> WhatsAppWorker:
    redis_client = redis.Redis(
        host=Config.REDIS_HOST,
        port=Config.REDIS_PORT,
        decode_responses=True,
        socket_connect_timeout=5,
        socket_timeout=(Config.REDIS_BLOCK_MS / 1000) + 10,
        health_check_interval=30,
    )

    consumer_name = (
        f"{socket.gethostname()}-{uuid.uuid4().hex[:8]}"
    )

    return WhatsAppWorker(
        redis_client=redis_client,
        queue_serializer=QueueSerializer(),
        message_sender=create_message_sender(),
        coupon_manager=CouponManager(CouponRepository()),
        consumer_name=consumer_name,
    )


def run():
    signal.signal(signal.SIGTERM, handle_shutdown)
    signal.signal(signal.SIGINT, handle_shutdown)

    worker = create_worker()

    try:
        worker.run()

    finally:
        worker.redis.close()
        logger.info("Redis connection closed")


if __name__ == "__main__":
    run()
