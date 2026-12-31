"""Redis read cache for catalog and order snapshots.

When REDIS_HOST is present this module uses the real redis-py client
over TCP: ping for health, setex for snapshots with a TTL, sadd for the
catalog and order indexes, get for reads and delete for invalidation.
Without REDIS_HOST an in-process dictionary keeps local unit runs
working with the same method surface. Stock and money truth never
lives here; PostgreSQL rows and the engine ledger decide those.
"""

import json
import os
import time

import redis


class RedisCache:
    def __init__(self, host=None, port=6379, db=0, ttl_seconds=3600):
        self.host = host
        self.port = int(port)
        self.db = int(db)
        self.ttl_seconds = int(ttl_seconds)
        self._memory = {}
        self._memory_sets = {}

    @classmethod
    def from_env(cls, environ=None):
        env = os.environ if environ is None else environ
        return cls(
            host=env.get("REDIS_HOST") or env.get("CACHE_HOST") or None,
            port=int(env.get("REDIS_PORT", env.get("CACHE_PORT", "6379"))),
            db=int(env.get("REDIS_DB", "0")),
        )

    @property
    def configured(self):
        return bool(self.host)

    def client(self):
        if not self.configured:
            raise RuntimeError("REDIS_HOST is not configured")
        return redis.Redis(
            host=self.host, port=self.port, db=self.db,
            decode_responses=True, socket_connect_timeout=3,
            socket_timeout=3)

    def ping(self):
        if not self.configured:
            return {"configured": False, "ok": False}
        client = self.client()
        try:
            return {"configured": True, "ok": bool(client.ping())}
        finally:
            client.close()

    def _memory_setex(self, key, value):
        self._memory[key] = (time.time() + self.ttl_seconds, value)

    def _memory_get(self, key):
        entry = self._memory.get(key)
        if entry is None:
            return None
        expires_at, value = entry
        if expires_at <= time.time():
            self._memory.pop(key, None)
            return None
        return value

    def put_catalog(self, catalog):
        payload = json.dumps(catalog, sort_keys=True)
        if not self.configured:
            self._memory_setex("checkout:catalog", payload)
            self._memory_sets["checkout:catalog:skus"] = set(catalog)
            return len(catalog)
        client = self.client()
        try:
            client.setex("checkout:catalog", self.ttl_seconds, payload)
            if catalog:
                client.sadd("checkout:catalog:skus", *sorted(catalog))
            return len(catalog)
        finally:
            client.close()

    def get_catalog(self):
        if not self.configured:
            raw = self._memory_get("checkout:catalog")
            return json.loads(raw) if raw else None
        client = self.client()
        try:
            raw = client.get("checkout:catalog")
            return json.loads(raw) if raw else None
        finally:
            client.close()

    def put_order(self, order):
        order_id = order.get("order_id") or order["id"]
        payload = json.dumps(order, sort_keys=True)
        key = "checkout:order:%s" % order_id
        if not self.configured:
            self._memory_setex(key, payload)
            self._memory_sets.setdefault("checkout:orders", set()).add(order_id)
            return key
        client = self.client()
        try:
            client.setex(key, self.ttl_seconds, payload)
            client.sadd("checkout:orders", order_id)
            return key
        finally:
            client.close()

    def get_order(self, order_id):
        key = "checkout:order:%s" % order_id
        if not self.configured:
            raw = self._memory_get(key)
            return json.loads(raw) if raw else None
        client = self.client()
        try:
            raw = client.get(key)
            return json.loads(raw) if raw else None
        finally:
            client.close()

    def delete_order(self, order_id):
        key = "checkout:order:%s" % order_id
        if not self.configured:
            self._memory.pop(key, None)
            self._memory_sets.get("checkout:orders", set()).discard(order_id)
            return True
        client = self.client()
        try:
            client.delete(key)
            client.srem("checkout:orders", order_id)
            return True
        finally:
            client.close()

    def update_catalog_entry(self, sku, payload):
        catalog = self.get_catalog() or {}
        catalog[sku] = payload
        return self.put_catalog(catalog)

    def invalidate_catalog(self):
        if not self.configured:
            self._memory.pop("checkout:catalog", None)
            self._memory_sets.pop("checkout:catalog:skus", None)
            return True
        client = self.client()
        try:
            client.delete("checkout:catalog", "checkout:catalog:skus")
            return True
        finally:
            client.close()
