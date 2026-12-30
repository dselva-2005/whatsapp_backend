
import os


class Config:
    # Webhook
    VERIFY_TOKEN = os.getenv("VERIFY_TOKEN", "dev_token")

    # Meta WhatsApp Cloud API
    META_ACCESS_TOKEN = os.getenv("META_ACCESS_TOKEN", "")
    META_API_VERSION = os.getenv("META_API_VERSION", "")

    # Application
    PORT = int(os.getenv("PORT", 8000))
    BASE_URL = os.getenv("BASE_URL", "https://allspray.in")

    # Redis connection
    REDIS_HOST = os.getenv("REDIS_HOST", "redis")
    REDIS_PORT = int(os.getenv("REDIS_PORT", 6379))

    # Redis Streams
    REDIS_STREAM = "whatsapp_tasks"
    REDIS_CONSUMER_GROUP = "whatsapp_workers"
    REDIS_DEAD_LETTER_STREAM = "whatsapp_tasks:dead"

    # Consumer settings
    REDIS_BATCH_SIZE = 10
    REDIS_BLOCK_MS = 5000
    REDIS_CLAIM_IDLE_MS = 60000

    # Retry policy
    MAX_TASK_ATTEMPTS = 5
