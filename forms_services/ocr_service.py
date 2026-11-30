import time

import config
from forms_services.call_forms_service import InputRejectedError, ServiceUnavailableError, call_forms_service

def read_output_file_path(process_file_async_response):
	output_file_path = process_file_async_response.get("_outputFilePath")
	if not output_file_path:
		response_start = str(process_file_async_response)[:200]
		raise InputRejectedError(f"OCR async response had no output file path: {response_start}")
	return output_file_path

def submit_scan_to_ocr(*, file_name, scan_data):
	"""Return the path of the output file OCR will write the text to."""
	response = call_forms_service(
		service_name="OCR",
		method="POST",
		url=config.OCR_OUTAGE_SWITCH_URL + config.OCR_PROCESS_FILE_ASYNC_PATH,
		files={"file": (file_name, scan_data)},
	)
	return read_output_file_path(response.json())

def wait_for_ocr_text_of_output_file(output_file_path):
	deadline = time.time() + config.MAX_SECONDS_TO_WAIT_FOR_OCR
	while time.time() < deadline:
		response = call_forms_service(
			service_name="OCR",
			method="GET",
			url=config.OCR_OUTAGE_SWITCH_URL + config.OCR_GET_PROCESSED_FILE_PATH,
			params={"filename": output_file_path},
		)
		processed_file = response.json()
		if processed_file.get("_fileReady"):
			return processed_file.get("_fileData") or ""
		time.sleep(config.SECONDS_BETWEEN_OCR_POLLS)
	raise ServiceUnavailableError(f"OCR did not finish {output_file_path} within {config.MAX_SECONDS_TO_WAIT_FOR_OCR}s")

def extract_text_with_ocr(*, file_name, scan_data):
	output_file_path = submit_scan_to_ocr(file_name=file_name, scan_data=scan_data)
	return wait_for_ocr_text_of_output_file(output_file_path)
