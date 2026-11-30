import json
import logging
import time

from mailin.storage import MAILIN_DATABASE_PATH
from message_bus import publish_to_message_bus
from open_sqlite_connection import open_sqlite_connection

logger = logging.getLogger("mailin")

def save_extracted_application_with_event(extracted_event):
	application_id = extracted_event["application_id"]
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		connection.execute("BEGIN")
		connection.execute(
			"UPDATE applications SET status='extracted', ocr_text=?, fields=?, extracted_at=?, "
			"lease_until=NULL, last_error=NULL WHERE id=?",
			(
				extracted_event["ocr_text"],
				json.dumps(extracted_event["labels"]),
				extracted_event["extracted_at"],
				application_id,
			),
		)
		connection.execute(
			"INSERT INTO outbox(id, topic, payload, created_at) VALUES(?,?,?,?)",
			(
				application_id + ":extracted",
				"applications.extracted",
				json.dumps(extracted_event),
				time.time(),
			),
		)
		connection.execute("COMMIT")

def publish_unrelayed_events():
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		unrelayed_events = connection.execute(
			"SELECT * FROM outbox WHERE relayed=0 ORDER BY created_at LIMIT 50"
		).fetchall()
	for event in unrelayed_events:
		publish_to_message_bus(
			topic=event["topic"],
			payload=json.loads(event["payload"]),
			message_id=event["id"],
		)
		with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
			connection.execute("UPDATE outbox SET relayed=1 WHERE id=?", (event["id"],))

def relay_outbox_to_message_bus():
	while True:
		try:
			publish_unrelayed_events()
		except Exception:
			logger.exception("outbox relay error")
		time.sleep(0.2)
