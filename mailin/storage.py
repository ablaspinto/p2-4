import os

import config
from open_sqlite_connection import open_sqlite_connection

MAILIN_DATABASE_PATH = os.path.join(config.DATA_DIRECTORY, "mailin.db")
SCAN_DIRECTORY = os.path.join(config.DATA_DIRECTORY, "mailin_raw")

def create_mailin_storage():
	os.makedirs(SCAN_DIRECTORY, exist_ok=True)
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		connection.execute("""CREATE TABLE IF NOT EXISTS applications(
			id TEXT PRIMARY KEY, batch_id TEXT, filename TEXT, source TEXT, received_at REAL,
			status TEXT, attempts INTEGER DEFAULT 0, last_error TEXT, dm_note TEXT,
			dm_done INTEGER DEFAULT 0, ocr_text TEXT, fields TEXT, extracted_at REAL, lease_until REAL)""")
		connection.execute("""CREATE TABLE IF NOT EXISTS outbox(
			id TEXT PRIMARY KEY, topic TEXT, payload TEXT, created_at REAL, relayed INTEGER DEFAULT 0)""")
		connection.execute("""CREATE TABLE IF NOT EXISTS breaker_log(at REAL, service TEXT, state TEXT)""")

def save_scan_of_application(*, application_id, file_name, scan_data):
	file_extension = os.path.splitext(file_name)[1].lower()
	scan_path = os.path.join(SCAN_DIRECTORY, application_id + file_extension)
	with open(scan_path, "wb") as scan_file:
		scan_file.write(scan_data)
		scan_file.flush()
		os.fsync(scan_file.fileno())

def find_scan_path_of_application(application_id):
	return next(
		os.path.join(SCAN_DIRECTORY, scan_file_name)
		for scan_file_name in os.listdir(SCAN_DIRECTORY)
		if scan_file_name.startswith(application_id)
	)
