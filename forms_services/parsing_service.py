import config
from forms_services.call_forms_service import InputRejectedError, call_forms_service

def read_name_and_value_of_parsed_field(parsed_field):
	name = parsed_field.get("name") or parsed_field.get("_name") or parsed_field.get("key")
	value = parsed_field.get("value") or parsed_field.get("_value") or ""
	return str(name), str(value)

def convert_to_text_or_empty(value):
	if value is None:
		return ""
	return str(value)

def read_parsed_fields_of_ocr_text(*, ocr_text, text_file_name="ocr.txt"):
	"""Return a map of each parsed field's name to its value."""
	response = call_forms_service(
		service_name="Parsing Service",
		method="POST",
		url=config.PARSING_SERVICE_URL + config.PARSING_SERVICE_READ_FORM_PATH,
		files={"file": (text_file_name, ocr_text.encode("utf-8"), "text/plain")},
	)
	parsed_form = response.json()
	if isinstance(parsed_form, list):
		parsed_fields = [parsed_field for parsed_field in parsed_form if isinstance(parsed_field, dict)]
		return dict(read_name_and_value_of_parsed_field(parsed_field) for parsed_field in parsed_fields)
	if isinstance(parsed_form, dict):
		return {str(name): convert_to_text_or_empty(value) for name, value in parsed_form.items()}
	raise InputRejectedError("Parsing Service returned an unexpected response")
