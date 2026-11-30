import requests

import config

RETRYABLE_STATUS_CODES = (408, 429)

class ServiceUnavailableError(Exception):
	pass

class InputRejectedError(Exception):
	pass

def raise_if_service_call_failed(response, service_name):
	status_code = response.status_code
	if status_code >= 500 or status_code in RETRYABLE_STATUS_CODES:
		raise ServiceUnavailableError(f"{service_name} returned HTTP {status_code}")
	if status_code >= 400:
		response_start = response.text[:200]
		raise InputRejectedError(f"{service_name} rejected the request: HTTP {status_code} {response_start}")

def call_forms_service(*, service_name, method, url, **request_options):
	request_options.setdefault("timeout", config.HTTP_TIMEOUT_SECONDS)
	try:
		response = requests.request(method, url, **request_options)
	except requests.RequestException as error:
		error_type = error.__class__.__name__
		raise ServiceUnavailableError(f"{service_name} unreachable: {error_type}") from error
	raise_if_service_call_failed(response, service_name)
	return response
