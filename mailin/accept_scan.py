import uuid

from forms_services.call_forms_service import InputRejectedError, ServiceUnavailableError
from forms_services.dm_service import download_dm_file
from forms_services.is_png_or_jpeg import is_png_or_jpeg
from mailin.circuit_breaker import CircuitOpenError, dm_circuit_breaker
from mailin.storage import MAILIN_DATABASE_PATH, save_scan_of_application
from mailin.waiting_queue import add_to_waiting_queue
from open_sqlite_connection import open_sqlite_connection

def create_batch_id():
	random_part = uuid.uuid4().hex[:6].upper()
	return f"BATCH-{random_part}"

def create_application_id():
	random_part = uuid.uuid4().hex[:10].upper()
	return f"APP-{random_part}"

def accept_scan(*, file_name, scan_data, source, batch_id):
	"""Return (application_id, None) when the scan becomes an application, or (None, error) when it is rejected."""
	if not is_png_or_jpeg(scan_data):
		return None, "OCR only accepts PNG or JPEG"
	application_id = create_application_id()
	save_scan_of_application(
		application_id=application_id,
		file_name=file_name,
		scan_data=scan_data,
	)
	add_to_waiting_queue(
		application_id=application_id,
		batch_id=batch_id,
		file_name=file_name,
		source=source,
	)
	return application_id, None

def mark_application_already_in_dm(application_id):
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		connection.execute(
			"UPDATE applications SET dm_done=1, dm_note='already in DM' WHERE id=?",
			(application_id,),
		)

def accept_scan_from_dm(*, file_name, batch_id):
	"""Return (application_id, None) when the scan becomes an application, or (None, error) when it does not."""
	try:
		with dm_circuit_breaker.guard_service_call():
			scan_data = download_dm_file(file_name)
		application_id, error = accept_scan(
			file_name=file_name,
			scan_data=scan_data,
			source="dm",
			batch_id=batch_id,
		)
		if application_id:
			mark_application_already_in_dm(application_id)
		return application_id, error
	except (ServiceUnavailableError, InputRejectedError, CircuitOpenError) as error:
		return None, str(error)
