import logging
import time

import config
from mailin.storage import MAILIN_DATABASE_PATH
from open_sqlite_connection import open_sqlite_connection

logger = logging.getLogger("mailin")

def add_to_waiting_queue(*, application_id, batch_id, file_name, source):
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		connection.execute(
			"INSERT INTO applications(id, batch_id, filename, source, received_at, status) "
			"VALUES(?,?,?,?,?, 'waiting_for_extraction')",
			(application_id, batch_id, file_name, source, time.time()),
		)

def claim_next_waiting_application():
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		connection.execute("BEGIN IMMEDIATE")
		now = time.time()
		application = connection.execute(
			"SELECT * FROM applications WHERE status='waiting_for_extraction' "
			"OR (status='extracting' AND lease_until < ?) ORDER BY received_at LIMIT 1",
			(now,),
		).fetchone()
		if application:
			connection.execute(
				"UPDATE applications SET status='extracting', lease_until=? WHERE id=?",
				(now + config.EXTRACTION_LEASE_SECONDS, application["id"]),
			)
		connection.execute("COMMIT")
	if application:
		return dict(application)
	return None

def return_to_waiting_queue(*, application_id, error, should_count_attempt=True):
	if should_count_attempt:
		attempts_added = 1
	else:
		attempts_added = 0
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		connection.execute(
			"UPDATE applications SET status='waiting_for_extraction', lease_until=NULL, last_error=?, "
			f"attempts=attempts+{attempts_added} WHERE id=?",
			(error, application_id),
		)

def return_interrupted_extractions_to_waiting_queue():
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		interrupted_count = connection.execute(
			"UPDATE applications SET status='waiting_for_extraction', lease_until=NULL "
			"WHERE status='extracting'"
		).rowcount
	if interrupted_count:
		logger.warning("returned %d interrupted applications to the Waiting Queue after restart", interrupted_count)

def mark_extraction_failed(*, application_id, error):
	with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
		connection.execute(
			"UPDATE applications SET status='extraction_failed', last_error=?, lease_until=NULL WHERE id=?",
			(error, application_id),
		)
