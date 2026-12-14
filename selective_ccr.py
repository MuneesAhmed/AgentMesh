"""Durable, bounded CCR previews for explicitly selected structured log results."""
from dataclasses import asdict
import hashlib
import json
from pathlib import Path
import sqlite3
import time

from headroom.cache.backends.sqlite import SQLiteBackend
from headroom.cache.compression_store import CompressionEntry, CompressionStore

CRITICAL = {"critical", "fatal", "error", "warn", "warning", "denied"}


class RetentionBackend(SQLiteBackend):
    """Admit an original atomically without evicting any previously promised original."""

    def _open(self):
        connection = super()._open()
        connection.execute("PRAGMA synchronous=FULL")
        connection.execute("PRAGMA secure_delete=ON")
        return connection

    def close(self):
        with self._lock:
            self._conn.close()

    def _handle_db_error(self, error, op):
        # Preserve the database if a read or maintenance operation detects corruption.
        raise error

    def retain(self, entry, max_entries, max_bytes):
        payload = json.dumps(asdict(entry), ensure_ascii=False)
        size = len(payload.encode())
        with self._lock, self._conn:
            self._conn.execute("BEGIN IMMEDIATE")
            self._conn.execute("DELETE FROM ccr_entries WHERE created_at + ttl <= ?", (time.time(),))
            existing = self._conn.execute(
                "SELECT entry_json FROM ccr_entries WHERE hash = ?", (entry.hash,),
            ).fetchone()
            if existing:
                saved = self._entry_from_json(existing[0])
                return bool(saved and saved.original_content == entry.original_content
                            and saved.created_at + saved.ttl > time.time())
            entries, occupied = self._conn.execute(
                "SELECT count(*), coalesce(sum(length(CAST(entry_json AS BLOB))),0) FROM ccr_entries",
            ).fetchone()
            if entries >= max_entries or occupied + size > max_bytes:
                return False
            self._conn.execute("INSERT INTO ccr_entries(hash, entry_json, created_at, ttl) VALUES (?, ?, ?, ?)",
                               (entry.hash, payload, entry.created_at, entry.ttl))
        return True


class ExactRecoveryStore(CompressionStore):
    def retrieve(self, hash_key, query=None):
        entry = self._backend.get(hash_key)
        return None if entry is None or entry.is_expired() else entry


class SelectiveCCR:
    def __init__(self, database: Path, *, ttl_seconds=3600, max_entries=1000, max_payload_bytes=64*1024*1024):
        if any(type(value) is not int or value < 1 for value in (ttl_seconds, max_entries, max_payload_bytes)):
            raise ValueError("CCR storage bounds must be positive integers")
        self.backend = RetentionBackend(database)
        self.store = ExactRecoveryStore(backend=self.backend, default_ttl=ttl_seconds, enable_feedback=False)
        self.ttl_seconds = ttl_seconds
        self.max_entries = max_entries
        self.max_payload_bytes = max_payload_bytes

    def compact(self, original: str, *, keep_ordinary=8):
        """Keep critical records and emit a locator only after the original commits."""
        if keep_ordinary < 0:
            raise ValueError("keep_ordinary is negative")
        try:
            records = json.loads(original)
        except (ValueError, TypeError):
            return original, None
        if not isinstance(records, list) or not records or any(
            not isinstance(row, dict) or not isinstance(row.get("severity"), str)
            for row in records
        ):
            return original, None

        ordinary = 0
        visible = []
        for row in records:
            severity = row["severity"].casefold()
            if severity in CRITICAL or severity not in {"info", "debug", "trace"}:
                visible.append(row)
            elif ordinary < keep_ordinary:
                visible.append(row)
                ordinary += 1
        view = json.dumps(visible, ensure_ascii=False, separators=(",", ":"))
        if len(visible) == len(records) or len(view.encode()) >= len(original.encode()):
            return original, None

        digest = hashlib.sha256(original.encode()).hexdigest()
        entry = CompressionEntry(
            hash=digest[:24], original_content=original, compressed_content=view,
            original_tokens=0, compressed_tokens=0, tool_name=None, tool_call_id=None, query_context=None,
            created_at=time.time(), ttl=self.ttl_seconds, original_item_count=len(records),
            compressed_item_count=len(visible),
        )
        try:
            retained = self.backend.retain(entry, self.max_entries, self.max_payload_bytes)
        except (sqlite3.Error, OSError):
            return original, None
        if not retained:
            return original, None
        return view, {"key": entry.hash, "sha256": digest,
                      "visible_records": len(visible), "total_records": len(records)}

    def recover(self, locator):
        entry = self.store.retrieve(locator["key"])
        if entry is None:
            raise LookupError("CCR original expired or unavailable")
        original = entry.original_content
        if hashlib.sha256(original.encode()).hexdigest() != locator["sha256"]:
            raise ValueError("CCR original integrity check failed")
        return original
