import argparse
import os
import shutil
import time

from service_processes import PROJECT_DIRECTORY, start_all_services, stop_service

argument_parser = argparse.ArgumentParser()
argument_parser.add_argument("--mode", choices=["mock", "real"], default="mock")
argument_parser.add_argument("--keep-data", action="store_true", help="keep applications from the last run")
arguments = argument_parser.parse_args()

data_directory = os.path.join(PROJECT_DIRECTORY, "data")
if not arguments.keep_data:
	shutil.rmtree(data_directory, ignore_errors=True)
environment, service_name_to_process = start_all_services(
	forms_services_mode=arguments.mode,
	data_directory=data_directory,
)
print(f"Prototype running ({arguments.mode} Forms Services)")
print("  Scan/Mail-in UI ....... http://127.0.0.1:8000")
print("  OCR outage switch ..... curl -X POST http://127.0.0.1:8202/_fault/down   (/_fault/up to restore)")
print("  Mail-in health ........ http://127.0.0.1:8101/health")
print("  Logs .................. data/logs/")
print("Ctrl+C to stop")
try:
	while True:
		time.sleep(1)
except KeyboardInterrupt:
	for service_process in service_name_to_process.values():
		stop_service(service_process)
