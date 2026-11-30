import os
import subprocess
import sys
import time

import requests

PROJECT_DIRECTORY = os.path.dirname(os.path.abspath(__file__))
SERVICE_NAME_TO_SCRIPT_AND_HEALTH_URL = {
	"mock_forms_services": ("mock_forms_services.py", "http://127.0.0.1:8201/dmservice/api/listfiles"),
	"ocr_outage_switch": ("ocr_outage_switch.py", "http://127.0.0.1:8202/_fault/status"),
	"mailin_service": ("mailin_service.py", "http://127.0.0.1:8101/health"),
	"application_processing_service": ("application_processing_service.py", "http://127.0.0.1:8102/health"),
	"api_gateway": ("api_gateway.py", "http://127.0.0.1:8000/health"),
}

def wait_until_healthy(health_url, timeout_seconds=20):
	deadline = time.time() + timeout_seconds
	while time.time() < deadline:
		try:
			if requests.get(health_url, timeout=1).status_code < 500:
				return
		except requests.RequestException:
			pass
		time.sleep(0.2)
	raise RuntimeError(f"{health_url} did not come up")

def start_service(*, service_name, environment):
	script, health_url = SERVICE_NAME_TO_SCRIPT_AND_HEALTH_URL[service_name]
	log_directory = os.path.join(environment["DATA_DIR"], "logs")
	os.makedirs(log_directory, exist_ok=True)
	log_file = open(os.path.join(log_directory, f"{service_name}.log"), "a")
	service_process = subprocess.Popen(
		[sys.executable, os.path.join(PROJECT_DIRECTORY, script)],
		cwd=PROJECT_DIRECTORY,
		env=environment,
		stdout=log_file,
		stderr=subprocess.STDOUT,
	)
	wait_until_healthy(health_url)
	return service_process

def stop_service(service_process):
	service_process.terminate()
	try:
		service_process.wait(5)
	except subprocess.TimeoutExpired:
		service_process.kill()

def start_all_services(*, forms_services_mode, data_directory, extra_environment=None):
	"""Return the environment the services run with and a map of each service name to its process."""
	environment = dict(
		os.environ,
		FORMS_MODE=forms_services_mode,
		DATA_DIR=data_directory,
		PYTHONUNBUFFERED="1",
		**(extra_environment or {}),
	)
	service_names = ["ocr_outage_switch", "mailin_service", "application_processing_service", "api_gateway"]
	if forms_services_mode == "mock":
		service_names = ["mock_forms_services"] + service_names
	service_name_to_process = {
		service_name: start_service(service_name=service_name, environment=environment)
		for service_name in service_names
	}
	return environment, service_name_to_process
