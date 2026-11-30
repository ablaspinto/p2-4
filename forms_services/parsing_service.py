import config
from forms_services.call_forms_service import InputRejectedError, call_forms_service

def read_parsed_fields_of_ocr_text(*, ocr_text, text_file_name="ocr.txt"):
	"""Return a map of each parsed field's name to its value."""
	response = call_forms_service(
		service_name="Parsing Service",
		method="POST",
		url=config.PARSING_SERVICE_URL + config.PARSING_SERVICE_READ_FORM_PATH,
		files={"file": (text_file_name, ocr_text.encode("utf-8"), "text/plain")},
	)
	parsed_fields = response.json().get("allFields")
	if parsed_fields is None:
		raise InputRejectedError("Parsing Service returned an unexpected response")
	return {parsed_field["fieldName"]: parsed_field["fieldValue"] or "" for parsed_field in parsed_fields}
