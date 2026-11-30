import json
import os
import time
import uuid
from contextlib import contextmanager

import config
from open_sqlite_connection import open_sqlite_connection

MESSAGE_BUS_DATABASE_PATH = os.path.join(config.DATA_DIRECTORY, "message_bus.db")

@contextmanager
def open_message_bus_connection():
	os.makedirs(config.DATA_DIRECTORY, exist_ok=True)
	with open_sqlite_connection(MESSAGE_BUS_DATABASE_PATH) as connection:
		connection.execute("""CREATE TABLE IF NOT EXISTS messages(
			id TEXT PRIMARY KEY, topic TEXT, payload TEXT, created_at REAL,
			visible_at REAL, receive_count INTEGER DEFAULT 0, acked INTEGER DEFAULT 0)""")
		yield connection

def publish_to_message_bus(*, topic, payload, message_id=None):
	"""Publishing the same message_id twice keeps one copy."""
	with open_message_bus_connection() as connection:
		connection.execute(
			"INSERT OR IGNORE INTO messages(id, topic, payload, created_at, visible_at) VALUES(?,?,?,?,?)",
			(
				message_id or str(uuid.uuid4()),
				topic,
				json.dumps(payload),
				time.time(),
				time.time(),
			),
		)

def receive_from_message_bus(topic, visibility_seconds=30):
	"""Claim one message as (message_id, payload). It becomes visible again if not acknowledged within visibility_seconds."""
	with open_message_bus_connection() as connection:
		connection.execute("BEGIN IMMEDIATE")
		message = connection.execute(
			"SELECT id, payload FROM messages WHERE topic=? AND acked=0 AND visible_at<=? "
			"ORDER BY created_at LIMIT 1",
			(topic, time.time()),
		).fetchone()
		if message:
			connection.execute(
				"UPDATE messages SET visible_at=?, receive_count=receive_count+1 WHERE id=?",
				(time.time() + visibility_seconds, message["id"]),
			)
		connection.execute("COMMIT")
	if message:
		return message["id"], json.loads(message["payload"])
	return None

def acknowledge_message(message_id):
	with open_message_bus_connection() as connection:
		connection.execute("UPDATE messages SET acked=1 WHERE id=?", (message_id,))
