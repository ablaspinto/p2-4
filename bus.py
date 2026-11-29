"""Message Bus stand-in. Group 2's design uses Amazon SQS; this durable SQLite queue
gives the same at-least-once delivery (visibility timeout + ack) for the prototype."""
import json
import os
import sqlite3
import time
import uuid
from contextlib import contextmanager

import config as C

BUS_DB = os.path.join(C.DATA_DIR, "message_bus.db")


def _open():
    os.makedirs(C.DATA_DIR, exist_ok=True)
    c = sqlite3.connect(BUS_DB, timeout=30, isolation_level=None)
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("""CREATE TABLE IF NOT EXISTS messages(
        id TEXT PRIMARY KEY, topic TEXT, payload TEXT, created_at REAL,
        visible_at REAL, receive_count INTEGER DEFAULT 0, acked INTEGER DEFAULT 0)""")
    return c


@contextmanager
def _conn():
    c = _open()
    try:
        yield c
    finally:
        c.close()


def publish(topic, payload, message_id=None):
    """Idempotent: publishing the same message_id twice keeps one copy."""
    with _conn() as c:
        c.execute("INSERT OR IGNORE INTO messages(id, topic, payload, created_at, visible_at) VALUES(?,?,?,?,?)",
                  (message_id or str(uuid.uuid4()), topic, json.dumps(payload), time.time(), time.time()))


def receive(topic, visibility_seconds=30):
    """Claim one message. If it isn't acked within visibility_seconds it becomes visible again."""
    c = _open()
    try:
        c.execute("BEGIN IMMEDIATE")
        row = c.execute("SELECT id, payload FROM messages WHERE topic=? AND acked=0 AND visible_at<=? "
                        "ORDER BY created_at LIMIT 1", (topic, time.time())).fetchone()
        if row:
            c.execute("UPDATE messages SET visible_at=?, receive_count=receive_count+1 WHERE id=?",
                      (time.time() + visibility_seconds, row[0]))
        c.execute("COMMIT")
        return (row[0], json.loads(row[1])) if row else None
    finally:
        c.close()


def ack(message_id):
    with _conn() as c:
        c.execute("UPDATE messages SET acked=1 WHERE id=?", (message_id,))
