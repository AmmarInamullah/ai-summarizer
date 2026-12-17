"""Per-browser summary history stored in MongoDB."""
import logging
from datetime import UTC, datetime

from pymongo.errors import PyMongoError

logger = logging.getLogger(__name__)

TEXT_PREVIEW_CHARS = 200


class HistoryUnavailable(Exception):
    """The history database could not be reached."""


class HistoryStore:
    """Saves and reads summaries, always scoped to one browser session id."""

    def __init__(self, collection, retention_days=30):
        self.collection = collection
        self.retention_days = retention_days
        self._indexes_ready = False

    def _ensure_indexes(self):
        if self._indexes_ready:
            return
        self.collection.create_index([('session_id', 1), ('created_at', -1)])
        # MongoDB deletes each record automatically once it is older than the retention period.
        self.collection.create_index('created_at', expireAfterSeconds=self.retention_days * 24 * 3600)
        self._indexes_ready = True

    def add(self, session_id, text, summary):
        preview = text[:TEXT_PREVIEW_CHARS]
        try:
            self._ensure_indexes()
            self.collection.update_one(
                {'session_id': session_id, 'text': preview},
                {
                    '$set': {'summary': summary, 'created_at': datetime.now(UTC)},
                    '$setOnInsert': {'session_id': session_id, 'text': preview},
                },
                upsert=True,
            )
        except PyMongoError as exc:
            logger.warning('Could not save history: %s', type(exc).__name__)
            raise HistoryUnavailable from exc

    def recent(self, session_id, limit=10):
        try:
            self._ensure_indexes()
            cursor = self.collection.find(
                {'session_id': session_id},
                {'_id': 0, 'text': 1, 'summary': 1, 'created_at': 1},
            ).sort('created_at', -1).limit(limit)
            return [
                {
                    'text': doc.get('text', ''),
                    'summary': doc.get('summary', ''),
                    'created_at': doc['created_at'].isoformat() if doc.get('created_at') else None,
                }
                for doc in cursor
            ]
        except PyMongoError as exc:
            logger.warning('Could not read history: %s', type(exc).__name__)
            raise HistoryUnavailable from exc

    def clear(self, session_id):
        try:
            return self.collection.delete_many({'session_id': session_id}).deleted_count
        except PyMongoError as exc:
            logger.warning('Could not clear history: %s', type(exc).__name__)
            raise HistoryUnavailable from exc
