import logging
import os
import time

from forms_services.call_forms_service import InputRejectedError, ServiceUnavailableError
from forms_services.dm_service import store_scan_in_dm
from forms_services.ocr_service import extract_text_with_ocr
from forms_services.parsing_service import read_parsed_fields_of_ocr_text
from mailin.circuit_breaker import CircuitOpenError, dm_circuit_breaker, ocr_circuit_breaker, parsing_service_circuit_breaker
from mailin.outbox import save_extracted_application_with_event
from mailin.storage import MAILIN_DATABASE_PATH, find_scan_path_of_application
from mailin.waiting_queue import claim_next_waiting_application, mark_extraction_failed, return_to_waiting_queue
from open_sqlite_connection import open_sqlite_connection

logger = logging.getLogger("mailin")

def store_application_scan_in_dm(*, application_id, dm_file_name, scan_data):
	with dm_circuit_breaker.guard_service_call():
		dm_note = store_scan_in_dm(file_name=dm_file_name, scan_data=scan_data)
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		connection.execute(
			"UPDATE applications SET dm_done=1, dm_note=? WHERE id=?",
			(dm_note, application_id),
		)

def extract_application(application):
	application_id = application["id"]
	scan_path = find_scan_path_of_application(application_id)
	with open(scan_path, "rb") as scan_file:
		scan_data = scan_file.read()
	dm_file_name = application_id + os.path.splitext(scan_path)[1]

	if not application["dm_done"]:
		store_application_scan_in_dm(
			application_id=application_id,
			dm_file_name=dm_file_name,
			scan_data=scan_data,
		)

	with ocr_circuit_breaker.guard_service_call():
		ocr_text = extract_text_with_ocr(file_name=dm_file_name, scan_data=scan_data)

	with parsing_service_circuit_breaker.guard_service_call():
		parsed_field_name_to_value = read_parsed_fields_of_ocr_text(
			ocr_text=ocr_text,
			text_file_name=application_id + ".txt",
		)

	save_extracted_application_with_event({
		"type": "ApplicationExtracted",
		"application_id": application_id,
		"channel": "mail-in",
		"batch_id": application["batch_id"],
		"received_at": application["received_at"],
		"extracted_at": time.time(),
		"source_file": application["filename"],
		"dm_file": dm_file_name,
		"labels": parsed_field_name_to_value,
		"ocr_text": ocr_text,
	})

def run_extraction_worker(worker_number):
	while True:
		application = claim_next_waiting_application()
		if not application:
			time.sleep(0.2)
			continue
		application_id = application["id"]
		try:
			extract_application(application)
			logger.info("worker %d extracted %s", worker_number, application_id)
		except CircuitOpenError as error:
			return_to_waiting_queue(
				application_id=application_id,
				error=f"waiting: {error} circuit open",
				should_count_attempt=False,
			)
			time.sleep(0.5)
		except ServiceUnavailableError as error:
			return_to_waiting_queue(application_id=application_id, error=str(error))
			time.sleep(0.2)
		except InputRejectedError as error:
			mark_extraction_failed(application_id=application_id, error=str(error))
		except Exception as error:
			logger.exception("unexpected error")
			return_to_waiting_queue(application_id=application_id, error=f"unexpected: {error}")
			time.sleep(1)
