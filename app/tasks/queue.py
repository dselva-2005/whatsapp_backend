import redis

from app.config import Config
from app.messaging.request import MessageRequest
from app.messaging.queue.serializer import QueueSerializer


QUEUE = "whatsapp_tasks"

serializer = QueueSerializer()

def get_redis():
    return redis.Redis(
        host=Config.REDIS_HOST,
        port=Config.REDIS_PORT,
        decode_responses=True
    )


def enqueue(request: MessageRequest) -> int:
    payload = serializer.serialize(request)
    redis_client = get_redis()
    return redis_client.rpush(QUEUE, payload)
