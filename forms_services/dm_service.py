import ftplib
import io

import config
from forms_services.call_forms_service import InputRejectedError, ServiceUnavailableError, call_forms_service
from forms_services.is_png_or_jpeg import is_png_or_jpeg

FILE_NAME_KEYS = ("name", "fileName", "_fileName")

def read_file_name_of_entry(file_entry):
	if isinstance(file_entry, str):
		return file_entry
	for key in FILE_NAME_KEYS:
		if file_entry.get(key):
			return file_entry.get(key)
	return str(file_entry)

def list_dm_files():
	response = call_forms_service(
		service_name="DM",
		method="GET",
		url=config.DM_SERVICE_URL + config.DM_LIST_FILES_PATH,
		headers={"Accept": "application/json"},
	)
	file_entries = response.json()
	if isinstance(file_entries, dict):
		lists_in_response = [value for value in file_entries.values() if isinstance(value, list)]
		file_entries = next(iter(lists_in_response), [])
	return [read_file_name_of_entry(file_entry) for file_entry in file_entries]

def download_dm_file(file_name):
	response = call_forms_service(
		service_name="DM",
		method="GET",
		url=config.DM_SERVICE_URL + config.DM_DOWNLOAD_FILE_PATH,
		params={config.DM_DOWNLOAD_FILE_NAME_PARAMETER: file_name},
	)
	# The real DM can answer 200 even when the file is missing, so check it really is an image.
	if not is_png_or_jpeg(response.content):
		raise InputRejectedError(f"DM returned something that is not a PNG/JPEG for {file_name}")
	return response.content

def upload_to_dm_over_ftp(*, file_name, file_data):
	try:
		with ftplib.FTP(config.DM_FTP_HOST, timeout=config.HTTP_TIMEOUT_SECONDS) as ftp:
			ftp.login(config.DM_FTP_USERNAME, config.DM_FTP_PASSWORD)
			ftp.cwd(config.DM_FTP_DIRECTORY)
			ftp.storbinary(f"STOR {file_name}", io.BytesIO(file_data))
	except (OSError, ftplib.Error) as error:
		raise ServiceUnavailableError(f"DM FTP upload failed: {error}") from error

def store_scan_in_dm(*, file_name, scan_data):
	"""Return a note saying where the scan was stored."""
	if config.FORMS_SERVICES_MODE == "mock":
		call_forms_service(
			service_name="DM",
			method="POST",
			url=config.DM_SERVICE_URL + "/uploadfile",
			files={"file": (file_name, scan_data)},
		)
		return "stored in DM (mock HTTP upload)"
	if config.DM_FTP_HOST:
		upload_to_dm_over_ftp(file_name=file_name, file_data=scan_data)
		return "stored in DM over FTP"
	return "skipped: DM FTP not configured (scan kept in the Mail-in Service's scan directory)"
