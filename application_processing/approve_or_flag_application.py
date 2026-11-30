import json
import logging
import time

import config
from application_processing.map_to_standard_fields import map_parsed_fields_to_standard_fields
from application_processing.score_standard_fields import score_standard_fields
from application_processing.storage import APPLICATION_PROCESSING_DATABASE_PATH
from message_bus import publish_to_message_bus
from open_sqlite_connection import open_sqlite_connection

logger = logging.getLogger("processing")

def find_low_confidence_required_fields(standard_field_to_confidence_score):
	return [
		standard_field for standard_field in config.REQUIRED_STANDARD_FIELDS
		if standard_field_to_confidence_score[standard_field] < config.CONFIDENCE_THRESHOLD
	]

def approve_or_flag_application(extracted_event):
	application_id = extracted_event["application_id"]
	standard_field_to_value = map_parsed_fields_to_standard_fields(extracted_event.get("labels") or {})
	standard_field_to_confidence_score, standard_field_to_low_confidence_reason = score_standard_fields(
		standard_field_to_value
	)
	low_confidence_required_fields = find_low_confidence_required_fields(standard_field_to_confidence_score)
	if low_confidence_required_fields:
		status = "flagged_for_review"
	else:
		status = "approved"
	with open_sqlite_connection(APPLICATION_PROCESSING_DATABASE_PATH) as connection:
		# INSERT OR IGNORE so a redelivered event can't create a second record.
		connection.execute(
			"INSERT OR IGNORE INTO applications"
			"(id, channel, status, fields, scores, reasons, received_at, extracted_at, processed_at) "
			"VALUES(?,?,?,?,?,?,?,?,?)",
			(
				application_id,
				extracted_event["channel"],
				status,
				json.dumps(standard_field_to_value),
				json.dumps(standard_field_to_confidence_score),
				json.dumps(standard_field_to_low_confidence_reason),
				extracted_event["received_at"],
				extracted_event["extracted_at"],
				time.time(),
			),
		)
	if status == "approved":
		publish_to_message_bus(
			topic="applications.approved",
			payload={"application_id": application_id},
			message_id=application_id + ":approved",
		)
	logger.info("%s -> %s %s", application_id, status, low_confidence_required_fields or "")
