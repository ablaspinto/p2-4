import json
import logging
import threading
import time

from flask import Flask, jsonify

import config
from application_processing.approve_or_flag_application import approve_or_flag_application
from application_processing.storage import APPLICATION_PROCESSING_DATABASE_PATH, create_application_processing_storage
from message_bus import acknowledge_message, receive_from_message_bus
from open_sqlite_connection import open_sqlite_connection

logger = logging.getLogger("processing")
app = Flask(__name__)

def consume_extracted_applications():
	while True:
		try:
			message = receive_from_message_bus("applications.extracted")
			if not message:
				time.sleep(0.2)
				continue
			message_id, extracted_event = message
			approve_or_flag_application(extracted_event)
			acknowledge_message(message_id)
		except Exception:
			logger.exception("consumer error")
			time.sleep(1)

@app.get("/applications/<application_id>")
def get_application(application_id):
	with open_sqlite_connection(APPLICATION_PROCESSING_DATABASE_PATH) as connection:
		application_row = connection.execute(
			"SELECT * FROM applications WHERE id=?",
			(application_id,),
		).fetchone()
	if not application_row:
		return jsonify(error="not found"), 404
	application = dict(application_row)
	for json_column in ("fields", "scores", "reasons"):
		application[json_column] = json.loads(application[json_column])
	return jsonify(application)

@app.get("/applications")
def list_applications():
	with open_sqlite_connection(APPLICATION_PROCESSING_DATABASE_PATH) as connection:
		application_rows = connection.execute("SELECT id, status, processed_at FROM applications").fetchall()
	return jsonify([dict(application_row) for application_row in application_rows])

@app.get("/health")
def get_health():
	return jsonify(ok=True)

if __name__ == "__main__":
	logging.basicConfig(level=logging.INFO, format="%(asctime)s processing %(message)s")
	logging.getLogger("werkzeug").setLevel(logging.WARNING)
	create_application_processing_storage()
	threading.Thread(target=consume_extracted_applications, daemon=True).start()
	app.run(port=config.APPLICATION_PROCESSING_SERVICE_PORT, threaded=True)
