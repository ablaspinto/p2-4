import os

import config
from open_sqlite_connection import open_sqlite_connection

APPLICATION_PROCESSING_DATABASE_PATH = os.path.join(config.DATA_DIRECTORY, "processing.db")

def create_application_processing_storage():
	with open_sqlite_connection(APPLICATION_PROCESSING_DATABASE_PATH) as connection:
		connection.execute("""CREATE TABLE IF NOT EXISTS applications(
			id TEXT PRIMARY KEY, channel TEXT, status TEXT, fields TEXT, scores TEXT, reasons TEXT,
			received_at REAL, extracted_at REAL, processed_at REAL)""")
