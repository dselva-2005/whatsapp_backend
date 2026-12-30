
import redis

from app.config import Config
from app.messaging.request import MessageRequest
from app.messaging.queue.serializer import QueueSerializer


serializer = QueueSerializer()

redis_client = redis.Redis(
    host=Config.REDIS_HOST,
    port=Config.REDIS_PORT,
    decode_responses=True,
    socket_connect_timeout=5,
    socket_timeout=5,
    health_check_interval=30,
    max_connections=50,
)


def enqueue(request: MessageRequest) -> str:
    payload = serializer.serialize(request)

    return redis_client.xadd(
        Config.REDIS_STREAM,
        {"payload": payload},
    )
