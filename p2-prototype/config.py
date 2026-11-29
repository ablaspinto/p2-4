"""Shared settings. Every value can be overridden with an environment variable of the same name."""
import os


def env(name, default, cast=str):
    v = os.environ.get(name)
    return cast(v) if v is not None else default


HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = env("DATA_DIR", os.path.join(HERE, "data"))

# ---- ports ----
GATEWAY_PORT = env("GATEWAY_PORT", 8000, int)
MAILIN_PORT = env("MAILIN_PORT", 8101, int)
PROCESSING_PORT = env("PROCESSING_PORT", 8102, int)
MOCK_FORMS_PORT = env("MOCK_FORMS_PORT", 8201, int)
OCR_PROXY_PORT = env("OCR_PROXY_PORT", 8202, int)

MAILIN_URL = env("MAILIN_URL", f"http://127.0.0.1:{MAILIN_PORT}")
PROCESSING_URL = env("PROCESSING_URL", f"http://127.0.0.1:{PROCESSING_PORT}")

# ---- RIT Forms Services ----
# FORMS_MODE=mock uses mock_forms.py; FORMS_MODE=real uses the RIT servers.
FORMS_MODE = env("FORMS_MODE", "mock")
REAL_BASE = env("REAL_BASE", "https://seappserver1.se.rit.edu")
_mock_base = f"http://127.0.0.1:{MOCK_FORMS_PORT}"
FORMS_BASE = REAL_BASE if FORMS_MODE == "real" else _mock_base

DM_BASE = env("DM_BASE", FORMS_BASE + "/dmservice/api")
PARSER_BASE = env("PARSER_BASE", FORMS_BASE + "/parserservice/api")
# OCR always goes through the fault proxy so the outage switch works in both modes.
OCR_UPSTREAM = env("OCR_UPSTREAM", FORMS_BASE)
OCR_BASE = env("OCR_BASE", f"http://127.0.0.1:{OCR_PROXY_PORT}")

# Endpoint paths (copied from the Services Investigation notebook; check against your completed notebook)
DM_LIST_PATH = env("DM_LIST_PATH", "/listfiles")
DM_DOWNLOAD_PATH = env("DM_DOWNLOAD_PATH", "/downloadfile")
DM_DOWNLOAD_PARAM = env("DM_DOWNLOAD_PARAM", "filename")
OCR_ASYNC_PATH = env("OCR_ASYNC_PATH", "/ocrservice/api/processfileasync")
OCR_RESULT_PATH = env("OCR_RESULT_PATH", "/OCRService/api/GetProcessedFile")
PARSER_READFORM_PATH = env("PARSER_READFORM_PATH", "/readform")

# The real DM only accepts uploads over FTP. Leave DM_FTP_HOST empty to skip storing new uploads in DM
# (images imported FROM DM are already there). The mock DM accepts an HTTP upload instead.
DM_FTP_HOST = env("DM_FTP_HOST", "")
DM_FTP_USER = env("DM_FTP_USER", "anonymous")
DM_FTP_PASS = env("DM_FTP_PASS", "")
DM_FTP_DIR = env("DM_FTP_DIR", "/")

HTTP_TIMEOUT = env("HTTP_TIMEOUT", 10.0, float)
OCR_POLL_SECONDS = env("OCR_POLL_SECONDS", 0.5, float)
OCR_MAX_WAIT_SECONDS = env("OCR_MAX_WAIT_SECONDS", 60.0, float)

# ---- Mail-in Service resilience (the tactic under test) ----
WORKERS = env("WORKERS", 2, int)                       # concurrent extraction workers
BREAKER_FAILURES = env("BREAKER_FAILURES", 3, int)     # consecutive failures before the circuit opens
BREAKER_OPEN_SECONDS = env("BREAKER_OPEN_SECONDS", 5.0, float)  # wait before a half-open probe
LEASE_SECONDS = env("LEASE_SECONDS", 120, int)         # a claimed job returns to the queue if a worker dies

# ---- Application Processing ----
CONFIDENCE_THRESHOLD = env("CONFIDENCE_THRESHOLD", 0.80, float)
REQUIRED_FIELDS = ["name", "email", "phone", "address", "position"]
OPTIONAL_FIELDS = ["location", "availability", "work_authorization"]
# Parser labels (lowercased) -> standard field. Add the labels your real Parser returns.
FIELD_ALIASES = {
    "name": ["name", "full name", "applicant name", "candidate name", "applicant"],
    "email": ["email", "e-mail", "email address"],
    "phone": ["phone", "phone number", "telephone", "cell", "contact number"],
    "address": ["address", "mailing address", "street address", "home address"],
    "position": ["position", "position applied for", "job title", "job", "job id"],
    "location": ["location", "preferred location", "city"],
    "availability": ["availability", "start date", "available"],
    "work_authorization": ["work authorization", "authorized to work", "work authorized"],
}

# ---- Gateway ----
OPERATOR_API_KEY = env("OPERATOR_API_KEY", "scan-operator-demo-key")

# ---- Mock Forms Services ----
MOCK_OCR_DELAY = env("MOCK_OCR_DELAY", 2.0, float)     # seconds the mock OCR takes per image
