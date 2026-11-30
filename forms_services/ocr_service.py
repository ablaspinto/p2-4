import time

import config
from forms_services.call_forms_service import InputRejectedError, ServiceUnavailableError, call_forms_service

OUTPUT_FILE_NAME_KEYS = ("_fileName", "fileName", "_filename", "filename", "_filePath", "filePath", "_file", "file")

def read_output_file_name(process_file_async_response):
	if isinstance(process_file_async_response, str):
		return process_file_async_response
	if isinstance(process_file_async_response, dict):
		for key in OUTPUT_FILE_NAME_KEYS:
			value = process_file_async_response.get(key)
			if isinstance(value, str) and value:
				return value
		for value in process_file_async_response.values():
			if isinstance(value, str) and value:
				return value
	response_start = str(process_file_async_response)[:200]
	raise InputRejectedError(f"OCR async response had no file name to monitor: {response_start}")

def submit_scan_to_ocr(*, file_name, scan_data):
	"""Return the name of the output file OCR will write the text to."""
	response = call_forms_service(
		service_name="OCR",
		method="POST",
		url=config.OCR_OUTAGE_SWITCH_URL + config.OCR_PROCESS_FILE_ASYNC_PATH,
		files={"file": (file_name, scan_data)},
	)
	return read_output_file_name(response.json())

def wait_for_ocr_text_of_output_file(output_file_name):
	deadline = time.time() + config.MAX_SECONDS_TO_WAIT_FOR_OCR
	while time.time() < deadline:
		response = call_forms_service(
			service_name="OCR",
			method="GET",
			url=config.OCR_OUTAGE_SWITCH_URL + config.OCR_GET_PROCESSED_FILE_PATH,
			params={"filename": output_file_name},
		)
		processed_file = response.json()
		if processed_file.get("_fileReady"):
			return processed_file.get("_fileData") or ""
		time.sleep(config.SECONDS_BETWEEN_OCR_POLLS)
	raise ServiceUnavailableError(f"OCR did not finish {output_file_name} within {config.MAX_SECONDS_TO_WAIT_FOR_OCR}s")

def extract_text_with_ocr(*, file_name, scan_data):
	output_file_name = submit_scan_to_ocr(file_name=file_name, scan_data=scan_data)
	return wait_for_ocr_text_of_output_file(output_file_name)
