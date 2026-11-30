import logging
import threading
import time
from contextlib import contextmanager

import config
from forms_services.call_forms_service import ServiceUnavailableError
from mailin.storage import MAILIN_DATABASE_PATH
from open_sqlite_connection import open_sqlite_connection

logger = logging.getLogger("mailin")

class CircuitOpenError(Exception):
	pass

class CircuitBreaker:
	def __init__(self, service_name):
		self.service_name = service_name
		self.state = "closed"
		self.consecutive_failure_count = 0
		self.opened_at = 0.0
		self.is_probe_call_in_progress = False
		self.lock = threading.Lock()

	def change_state(self, new_state):
		if new_state == self.state:
			return
		self.state = new_state
		logger.warning("circuit %s -> %s", self.service_name, new_state)
		with open_sqlite_connection(MAILIN_DATABASE_PATH) as connection:
			connection.execute(
				"INSERT INTO breaker_log VALUES(?,?,?)",
				(time.time(), self.service_name, new_state),
			)

	def can_call_service(self):
		with self.lock:
			if self.state == "closed":
				return True
			seconds_since_opened = time.time() - self.opened_at
			if self.state == "open" and seconds_since_opened >= config.SECONDS_BEFORE_PROBE_CALL:
				self.change_state("half_open")
			if self.state == "half_open" and not self.is_probe_call_in_progress:
				self.is_probe_call_in_progress = True
				return True
			return False

	def record_success(self):
		with self.lock:
			self.consecutive_failure_count = 0
			self.is_probe_call_in_progress = False
			self.change_state("closed")

	def record_failure(self):
		with self.lock:
			self.is_probe_call_in_progress = False
			self.consecutive_failure_count += 1
			if self.state == "half_open" or self.consecutive_failure_count >= config.FAILURES_BEFORE_CIRCUIT_OPENS:
				self.opened_at = time.time()
				self.change_state("open")

	def end_probe_call(self):
		with self.lock:
			self.is_probe_call_in_progress = False

	@contextmanager
	def guard_service_call(self):
		if not self.can_call_service():
			raise CircuitOpenError(self.service_name)
		try:
			yield
		except ServiceUnavailableError:
			self.record_failure()
			raise
		except BaseException:
			self.end_probe_call()
			raise
		self.record_success()

dm_circuit_breaker = CircuitBreaker("DM")
ocr_circuit_breaker = CircuitBreaker("OCR")
parsing_service_circuit_breaker = CircuitBreaker("Parsing Service")
circuit_breakers = [dm_circuit_breaker, ocr_circuit_breaker, parsing_service_circuit_breaker]
