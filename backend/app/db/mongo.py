"""MongoDB connection management with a graceful in-memory fallback.

Why the fallback exists: the app is a demo/teaching project that must be
runnable on a laptop with nothing else installed.  If Mongo is unreachable at
startup, the API keeps working against an in-process store and reports
``database: "memory"`` on ``/api/health`` so nobody mistakes it for durable
storage.  Set ``ALLOW_MEMORY_FALLBACK=false`` to make Mongo mandatory.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Dict, List, Optional, Sequence

from ..core.config import settings

logger = logging.getLogger("cropdoc.db")


# --------------------------------------------------------------------------------------
# Query matching shared by the in-memory store
# --------------------------------------------------------------------------------------
def _matches(document: Dict[str, Any], query: Dict[str, Any]) -> bool:
    """Evaluate the small MongoDB query subset the repositories actually use.

    Supported: equality, ``$in``, ``$nin``, ``$gte``, ``$lte``, ``$gt``,
    ``$lt``, ``$ne``, ``$exists`` and case-insensitive ``$regex``.
    """
    for field, condition in query.items():
        value = document.get(field)
        if isinstance(condition, dict):
            for operator, operand in condition.items():
                if operator == "$in" and value not in operand:
                    return False
                if operator == "$nin" and value in operand:
                    return False
                if operator == "$ne" and value == operand:
                    return False
                if operator == "$exists" and (value is not None) != bool(operand):
                    return False
                if operator in {"$gte", "$lte", "$gt", "$lt"}:
                    if value is None:
                        return False
                    try:
                        if operator == "$gte" and not value >= operand:
                            return False
                        if operator == "$lte" and not value <= operand:
                            return False
                        if operator == "$gt" and not value > operand:
                            return False
                        if operator == "$lt" and not value < operand:
                            return False
                    except TypeError:
                        return False
                if operator == "$regex":
                    if not isinstance(value, str) or not re.search(operand, value, re.IGNORECASE):
                        return False
        elif value != condition:
            return False
    return True


class MemoryCollection:
    """Minimal async collection backed by a Python list."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._documents: List[Dict[str, Any]] = []

    async def insert_one(self, document: Dict[str, Any]) -> Dict[str, Any]:
        self._documents.append(dict(document))
        return document

    async def find_one(self, query: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        for document in self._documents:
            if _matches(document, query):
                return dict(document)
        return None

    async def find_many(
        self,
        query: Dict[str, Any],
        sort: Optional[Sequence[tuple]] = None,
        skip: int = 0,
        limit: int = 0,
    ) -> List[Dict[str, Any]]:
        results = [dict(d) for d in self._documents if _matches(d, query)]
        if sort:
            for field, direction in reversed(sort):
                results.sort(key=lambda d: (d.get(field) is None, d.get(field)), reverse=direction < 0)
        if skip:
            results = results[skip:]
        if limit:
            results = results[:limit]
        return results

    async def count(self, query: Dict[str, Any]) -> int:
        return sum(1 for d in self._documents if _matches(d, query))

    async def update_one(self, query: Dict[str, Any], changes: Dict[str, Any]) -> bool:
        for document in self._documents:
            if _matches(document, query):
                document.update(changes)
                return True
        return False

    async def update_many(self, query: Dict[str, Any], changes: Dict[str, Any]) -> int:
        updated = 0
        for document in self._documents:
            if _matches(document, query):
                document.update(changes)
                updated += 1
        return updated

    async def delete_one(self, query: Dict[str, Any]) -> bool:
        for index, document in enumerate(self._documents):
            if _matches(document, query):
                del self._documents[index]
                return True
        return False

    async def delete_many(self, query: Dict[str, Any]) -> int:
        before = len(self._documents)
        self._documents = [d for d in self._documents if not _matches(d, query)]
        return before - len(self._documents)

    async def create_indexes(self) -> None:  # pragma: no cover - nothing to do
        return None


class MongoCollection:
    """Same interface as :class:`MemoryCollection`, backed by motor."""

    def __init__(self, collection, indexes: Optional[Sequence[tuple]] = None) -> None:
        self._collection = collection
        self._indexes = indexes or ()

    async def insert_one(self, document: Dict[str, Any]) -> Dict[str, Any]:
        # Copy so motor's injected ``_id`` never leaks back into the caller's
        # dict (it is not JSON-serialisable and would break the response model).
        await self._collection.insert_one(dict(document))
        return document

    async def find_one(self, query: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        return await self._collection.find_one(query, {"_id": 0})

    async def find_many(
        self,
        query: Dict[str, Any],
        sort: Optional[Sequence[tuple]] = None,
        skip: int = 0,
        limit: int = 0,
    ) -> List[Dict[str, Any]]:
        cursor = self._collection.find(query, {"_id": 0})
        if sort:
            cursor = cursor.sort(list(sort))
        if skip:
            cursor = cursor.skip(skip)
        if limit:
            cursor = cursor.limit(limit)
        return await cursor.to_list(length=limit or 10_000)

    async def count(self, query: Dict[str, Any]) -> int:
        return await self._collection.count_documents(query)

    async def update_one(self, query: Dict[str, Any], changes: Dict[str, Any]) -> bool:
        result = await self._collection.update_one(query, {"$set": changes})
        return result.matched_count > 0

    async def update_many(self, query: Dict[str, Any], changes: Dict[str, Any]) -> int:
        result = await self._collection.update_many(query, {"$set": changes})
        # Matched, not modified: the same count the in-memory store reports.
        return int(result.matched_count)

    async def delete_one(self, query: Dict[str, Any]) -> bool:
        result = await self._collection.delete_one(query)
        return result.deleted_count > 0

    async def delete_many(self, query: Dict[str, Any]) -> int:
        result = await self._collection.delete_many(query)
        return int(result.deleted_count)

    async def create_indexes(self) -> None:
        for keys, options in self._indexes:
            await self._collection.create_index(list(keys), **options)


class Database:
    """Holds the collections and knows whether Mongo is actually in use."""

    def __init__(self) -> None:
        self.client = None
        self.backend: str = "memory"
        self.users: Any = MemoryCollection("users")
        self.predictions: Any = MemoryCollection("predictions")
        self.feedback: Any = MemoryCollection("feedback")
        self.plots: Any = MemoryCollection("plots")

    @property
    def is_mongo(self) -> bool:
        return self.backend == "mongodb"

    async def connect(self) -> None:
        """Try Mongo; fall back to memory unless the operator forbade it."""
        try:
            from motor.motor_asyncio import AsyncIOMotorClient

            self.client = AsyncIOMotorClient(
                settings.mongodb_uri,
                serverSelectionTimeoutMS=settings.mongodb_timeout_ms,
                uuidRepresentation="standard",
                # Without this, stored UTC datetimes come back naive and are serialised
                # without an offset, so browsers read them as local time.
                tz_aware=True,
            )
            await self.client.admin.command("ping")
            database = self.client[settings.mongodb_db]

            self.users = MongoCollection(
                database["users"],
                indexes=[((("email", 1),), {"unique": True})],
            )
            self.predictions = MongoCollection(
                database["predictions"],
                indexes=[
                    ((("user_id", 1), ("created_at", -1)), {}),
                    ((("id", 1),), {"unique": True}),
                    ((("class_name", 1),), {}),
                    ((("plot_id", 1), ("created_at", 1)), {}),
                    ((("created_at", -1),), {}),
                ],
            )
            self.feedback = MongoCollection(
                database["feedback"],
                indexes=[((("prediction_id", 1),), {})],
            )
            self.plots = MongoCollection(
                database["plots"],
                indexes=[((("user_id", 1), ("created_at", -1)), {}), ((("id", 1),), {"unique": True})],
            )

            for collection in (self.users, self.predictions, self.feedback, self.plots):
                await collection.create_indexes()

            self.backend = "mongodb"
            logger.info("Connected to MongoDB at %s (db=%s)", settings.mongodb_uri, settings.mongodb_db)

        except Exception as exc:  # noqa: BLE001 - any connection problem triggers the fallback
            if not settings.allow_memory_fallback:
                raise RuntimeError(
                    f"Could not connect to MongoDB at {settings.mongodb_uri}: {exc}"
                ) from exc
            self.client = None
            self.backend = "memory"
            self.users = MemoryCollection("users")
            self.predictions = MemoryCollection("predictions")
            self.feedback = MemoryCollection("feedback")
            self.plots = MemoryCollection("plots")
            logger.warning(
                "MongoDB unavailable (%s). Falling back to in-memory storage - "
                "data will be lost when the server stops.",
                exc,
            )

    async def close(self) -> None:
        if self.client is not None:
            self.client.close()
            self.client = None
            logger.info("MongoDB connection closed.")


#: Module-level instance wired up during application startup.
database = Database()


def get_database() -> Database:
    """FastAPI dependency."""
    return database
