import sqlite3
from contextlib import contextmanager

@contextmanager
def open_sqlite_connection(database_path):
	connection = sqlite3.connect(database_path, timeout=30, isolation_level=None)
	connection.row_factory = sqlite3.Row
	connection.execute("PRAGMA journal_mode=WAL")
	try:
		yield connection
	finally:
		connection.close()
