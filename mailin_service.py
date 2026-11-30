import json
import logging
import threading

from flask import Flask, jsonify, request

import config
from forms_services.call_forms_service import InputRejectedError, ServiceUnavailableError
from forms_services.dm_service import list_dm_files
from mailin.accept_scan import accept_scan, accept_scan_from_dm, create_batch_id
from mailin.circuit_breaker import CircuitOpenError, circuit_breakers, dm_circuit_breaker
from mailin.extraction_worker import run_extraction_worker
from mailin.outbox import relay_outbox_to_message_bus
from mailin.storage import MAILIN_DATABASE_PATH, create_mailin_storage
from mailin.waiting_queue import return_interrupted_extractions_to_waiting_queue
from open_sqlite_connection import open_sqlite_connection

app = Flask(__name__)

@app.post("/applications")
def accept_uploaded_scans():
	batch_id = request.form.get("batch_id") or create_batch_id()
	results = []
	for uploaded_scan in request.files.getlist("files"):
		application_id, error = accept_scan(
			file_name=uploaded_scan.filename,
			scan_data=uploaded_scan.read(),
			source="upload",
			batch_id=batch_id,
		)
		results.append({
			"filename": uploaded_scan.filename,
			"application_id": application_id,
			"error": error,
		})
	return jsonify(batch_id=batch_id, applications=results), 202

@app.post("/applications/import-from-dm")
def accept_scans_from_dm():
	file_names = (request.json or {}).get("filenames") or []
	batch_id = create_batch_id()
	results = []
	for file_name in file_names:
		application_id, error = accept_scan_from_dm(file_name=file_name, batch_id=batch_id)
		results.append({
			"filename": file_name,
			"application_id": application_id,
			"error": error,
		})
	return jsonify(batch_id=batch_id, applications=results), 202

@app.get("/dm/files")
def get_dm_files():
	try:
		with dm_circuit_breaker.guard_service_call():
			dm_file_names = list_dm_files()
		return jsonify(files=dm_file_names)
	except (ServiceUnavailableError, CircuitOpenError, InputRejectedError) as error:
		return jsonify(error=str(error)), 503

@app.get("/applications/<application_id>")
def get_application(application_id):
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		application_row = connection.execute(
			"SELECT * FROM applications WHERE id=?",
			(application_id,),
		).fetchone()
	if not application_row:
		return jsonify(error="not found"), 404
	application = dict(application_row)
	application.pop("ocr_text", None)
	if application["fields"]:
		application["fields"] = json.loads(application["fields"])
	else:
		application["fields"] = None
	return jsonify(application)

@app.get("/applications")
def list_applications():
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		application_rows = connection.execute(
			"SELECT id, status, attempts, received_at, extracted_at FROM applications"
		).fetchall()
	return jsonify([dict(application_row) for application_row in application_rows])

@app.get("/health")
def get_health():
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		status_to_application_count = dict(connection.execute(
			"SELECT status, COUNT(*) FROM applications GROUP BY status"
		).fetchall())
		breaker_log_rows = connection.execute("SELECT * FROM breaker_log ORDER BY at").fetchall()
	breaker_log = [dict(breaker_log_row) for breaker_log_row in breaker_log_rows]
	service_name_to_circuit_state = {
		circuit_breaker.service_name: circuit_breaker.state
		for circuit_breaker in circuit_breakers
	}
	return jsonify(
		ok=True,
		circuits=service_name_to_circuit_state,
		queue=status_to_application_count,
		breaker_log=breaker_log,
	)

def start_background_threads():
	for worker_number in range(config.EXTRACTION_WORKER_COUNT):
		threading.Thread(target=run_extraction_worker, args=(worker_number,), daemon=True).start()
	threading.Thread(target=relay_outbox_to_message_bus, daemon=True).start()

if __name__ == "__main__":
	logging.basicConfig(level=logging.INFO, format="%(asctime)s mailin %(message)s")
	logging.getLogger("werkzeug").setLevel(logging.WARNING)
	create_mailin_storage()
	return_interrupted_extractions_to_waiting_queue()
	start_background_threads()
	app.run(port=config.MAILIN_SERVICE_PORT, threaded=True)
