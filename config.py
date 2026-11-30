import os

def read_text_setting(environment_variable_name, default_value):
	return os.environ.get(environment_variable_name, default_value)

def read_integer_setting(environment_variable_name, default_value):
	return int(os.environ.get(environment_variable_name, default_value))

def read_decimal_setting(environment_variable_name, default_value):
	return float(os.environ.get(environment_variable_name, default_value))

PROJECT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
DATA_DIRECTORY = read_text_setting("DATA_DIR", default_value=os.path.join(PROJECT_DIRECTORY, "data"))

API_GATEWAY_PORT = read_integer_setting("GATEWAY_PORT", default_value=8000)
MAILIN_SERVICE_PORT = read_integer_setting("MAILIN_PORT", default_value=8101)
APPLICATION_PROCESSING_SERVICE_PORT = read_integer_setting("PROCESSING_PORT", default_value=8102)
MOCK_FORMS_SERVICES_PORT = read_integer_setting("MOCK_FORMS_PORT", default_value=8201)
OCR_OUTAGE_SWITCH_PORT = read_integer_setting("OCR_PROXY_PORT", default_value=8202)

MAILIN_SERVICE_URL = read_text_setting("MAILIN_URL", default_value=f"http://127.0.0.1:{MAILIN_SERVICE_PORT}")
APPLICATION_PROCESSING_SERVICE_URL = read_text_setting(
	"PROCESSING_URL",
	default_value=f"http://127.0.0.1:{APPLICATION_PROCESSING_SERVICE_PORT}",
)

FORMS_SERVICES_MODE = read_text_setting("FORMS_MODE", default_value="mock")
REAL_FORMS_SERVICES_URL = read_text_setting("REAL_BASE", default_value="https://seappserver1.se.rit.edu")
MOCK_FORMS_SERVICES_URL = f"http://127.0.0.1:{MOCK_FORMS_SERVICES_PORT}"
if FORMS_SERVICES_MODE == "real":
	FORMS_SERVICES_URL = REAL_FORMS_SERVICES_URL
else:
	FORMS_SERVICES_URL = MOCK_FORMS_SERVICES_URL

DM_SERVICE_URL = read_text_setting("DM_BASE", default_value=FORMS_SERVICES_URL + "/dmservice/api")
PARSING_SERVICE_URL = read_text_setting("PARSER_BASE", default_value=FORMS_SERVICES_URL + "/parserservice/api")
OCR_SERVICE_URL = read_text_setting("OCR_UPSTREAM", default_value=FORMS_SERVICES_URL)
OCR_OUTAGE_SWITCH_URL = read_text_setting("OCR_BASE", default_value=f"http://127.0.0.1:{OCR_OUTAGE_SWITCH_PORT}")

DM_LIST_FILES_PATH = read_text_setting("DM_LIST_PATH", default_value="/listfiles")
DM_DOWNLOAD_FILE_PATH = read_text_setting("DM_DOWNLOAD_PATH", default_value="/downloadfile")
DM_DOWNLOAD_FILE_NAME_PARAMETER = read_text_setting("DM_DOWNLOAD_PARAM", default_value="filename")
OCR_PROCESS_FILE_ASYNC_PATH = read_text_setting("OCR_ASYNC_PATH", default_value="/ocrservice/api/processfileasync")
OCR_GET_PROCESSED_FILE_PATH = read_text_setting("OCR_RESULT_PATH", default_value="/OCRService/api/GetProcessedFile")
PARSING_SERVICE_READ_FORM_PATH = read_text_setting("PARSER_READFORM_PATH", default_value="/readform")

DM_FTP_HOST = read_text_setting("DM_FTP_HOST", default_value="")
DM_FTP_USERNAME = read_text_setting("DM_FTP_USER", default_value="anonymous")
DM_FTP_PASSWORD = read_text_setting("DM_FTP_PASS", default_value="")
DM_FTP_DIRECTORY = read_text_setting("DM_FTP_DIR", default_value="/")

HTTP_TIMEOUT_SECONDS = read_decimal_setting("HTTP_TIMEOUT", default_value=10.0)
SECONDS_BETWEEN_OCR_POLLS = read_decimal_setting("OCR_POLL_SECONDS", default_value=0.5)
MAX_SECONDS_TO_WAIT_FOR_OCR = read_decimal_setting("OCR_MAX_WAIT_SECONDS", default_value=60.0)

EXTRACTION_WORKER_COUNT = read_integer_setting("WORKERS", default_value=2)
FAILURES_BEFORE_CIRCUIT_OPENS = read_integer_setting("BREAKER_FAILURES", default_value=3)
SECONDS_BEFORE_PROBE_CALL = read_decimal_setting("BREAKER_OPEN_SECONDS", default_value=5.0)
EXTRACTION_LEASE_SECONDS = read_integer_setting("LEASE_SECONDS", default_value=120)

CONFIDENCE_THRESHOLD = read_decimal_setting("CONFIDENCE_THRESHOLD", default_value=0.80)
REQUIRED_STANDARD_FIELDS = ["name", "email", "phone", "address", "position"]
OPTIONAL_STANDARD_FIELDS = ["location", "availability", "work_authorization"]
STANDARD_FIELD_TO_PARSED_FIELD_NAMES = {
	"name": ["name", "full name", "applicant name", "candidate name", "applicant"],
	"email": ["email", "e-mail", "email address"],
	"phone": ["phone", "phone number", "telephone", "cell", "contact number"],
	"address": ["address", "mailing address", "street address", "home address"],
	"position": ["position", "position applied for", "job title", "job", "job id"],
	"location": ["location", "preferred location", "city"],
	"availability": ["availability", "start date", "available"],
	"work_authorization": ["work authorization", "authorized to work", "work authorized"],
}

SCAN_OPERATOR_API_KEY = read_text_setting("OPERATOR_API_KEY", default_value="scan-operator-demo-key")

MOCK_OCR_DELAY_SECONDS = read_decimal_setting("MOCK_OCR_DELAY", default_value=2.0)
