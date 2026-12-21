"""The fixed-window counter, against real Redis."""

import uuid

import redis

from api.rate_limit import hit
from shared.config import Settings


def test_hit_allows_up_to_the_limit_then_blocks(require_services: None):
    client = redis.Redis.from_url(Settings(app_env="ci").redis_url)
    key = f"ratelimit:test:{uuid.uuid4()}"  # unique: no clash with other runs
    try:
        results = [hit(client, key, limit=2, window_seconds=60) for _ in range(3)]

        assert results == [True, True, False]
        assert 0 < client.ttl(key) <= 60  # the counter will clean itself up
    finally:
        client.delete(key)
        client.close()
