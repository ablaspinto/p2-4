import argparse
import glob
import json
import os
import shutil
import statistics
import subprocess
import sys
import time

import requests

from service_processes import PROJECT_DIRECTORY, start_all_services, start_service, stop_service

API_GATEWAY_URL = "http://127.0.0.1:8000"
OCR_OUTAGE_SWITCH_URL = "http://127.0.0.1:8202/_fault"
MAILIN_SERVICE_HEALTH_URL = "http://127.0.0.1:8101/health"
API_KEY_HEADER = {"X-Api-Key": "scan-operator-demo-key"}
FINAL_STATUSES = {"approved", "flagged_for_review", "extraction_failed"}
MAX_SECONDS_TO_WAIT_FOR_FINAL_STATUS = 900

argument_parser = argparse.ArgumentParser()
argument_parser.add_argument("--mode", choices=["mock", "real"], default="mock")
argument_parser.add_argument("--n", dest="application_count", type=int, default=20)
argument_parser.add_argument("--outage", dest="outage_seconds", type=float, default=30, help="seconds OCR stays down")
argument_parser.add_argument("--restart-mailin", dest="should_restart_mailin_service", action="store_true")
argument_parser.add_argument("--no-outage", dest="is_baseline_run", action="store_true", help="baseline run with OCR up the whole time")
argument_parser.add_argument("--workers", dest="extraction_worker_count", type=int, default=2)
argument_parser.add_argument("--label", dest="run_label", default="")
argument_parser.add_argument("--target", dest="target_seconds", type=float, default=60.0)
arguments = argument_parser.parse_args()

def create_run_id():
	timestamp = time.strftime("%Y%m%d-%H%M%S")
	if arguments.run_label:
		return f"{timestamp}-{arguments.run_label}"
	return timestamp

def find_sample_scan_paths():
	samples_directory = os.path.join(PROJECT_DIRECTORY, "samples")
	if len(glob.glob(os.path.join(samples_directory, "*.png"))) < arguments.application_count:
		subprocess.run(
			[
				sys.executable,
				os.path.join(PROJECT_DIRECTORY, "make_samples.py"),
				samples_directory,
				str(arguments.application_count),
			],
			check=True,
		)
	return sorted(glob.glob(os.path.join(samples_directory, "*.png")))[:arguments.application_count]

def read_file(path):
	with open(path, "rb") as file:
		return file.read()

def get_status_of_application(application_id):
	try:
		response = requests.get(
			f"{API_GATEWAY_URL}/api/applications/{application_id}",
			headers=API_KEY_HEADER,
			timeout=5,
		)
		return response.json().get("status")
	except requests.RequestException:
		return None

def count_statuses_of_applications(application_ids):
	statuses = [get_status_of_application(application_id) for application_id in application_ids]
	return {status: statuses.count(status) for status in set(statuses)}

def upload_scans(scan_paths):
	files = [
		("files", (os.path.basename(scan_path), read_file(scan_path), "image/png"))
		for scan_path in scan_paths
	]
	return requests.post(
		f"{API_GATEWAY_URL}/api/scans",
		headers=API_KEY_HEADER,
		data={"batch_id": "QA-BATCH"},
		files=files,
	)

def restart_mailin_service():
	stop_service(service_name_to_process["mailin_service"])
	print("Mail-in Service killed")
	time.sleep(2)
	service_name_to_process["mailin_service"] = start_service(
		service_name="mailin_service",
		environment=environment,
	)
	print("Mail-in Service restarted")

def wait_for_final_statuses(*, application_ids, measure_from_time):
	"""Return a map of each application ID to its final status and the seconds it took after measure_from_time."""
	application_id_to_final_status_and_seconds = {}
	deadline = measure_from_time + MAX_SECONDS_TO_WAIT_FOR_FINAL_STATUS
	while len(application_id_to_final_status_and_seconds) < len(application_ids) and time.time() < deadline:
		for application_id in application_ids:
			if application_id in application_id_to_final_status_and_seconds:
				continue
			status = get_status_of_application(application_id)
			if status in FINAL_STATUSES:
				seconds_taken = time.time() - measure_from_time
				application_id_to_final_status_and_seconds[application_id] = (status, seconds_taken)
		time.sleep(0.25)
	return application_id_to_final_status_and_seconds

def summarize_seconds(seconds_list):
	if not seconds_list:
		return None
	return {
		"min": round(min(seconds_list), 1),
		"avg": round(statistics.mean(seconds_list), 1),
		"max": round(max(seconds_list), 1),
	}

def read_breaker_log_relative_to_upload(upload_time):
	breaker_log = requests.get(MAILIN_SERVICE_HEALTH_URL).json()["breaker_log"]
	return [
		{
			"t_from_upload": round(breaker_log_entry["at"] - upload_time, 1),
			"service": breaker_log_entry["service"],
			"state": breaker_log_entry["state"],
		}
		for breaker_log_entry in breaker_log
	]

run_id = create_run_id()
data_directory = os.path.join(PROJECT_DIRECTORY, "data", "runs", run_id)
shutil.rmtree(data_directory, ignore_errors=True)
scan_paths = find_sample_scan_paths()

environment, service_name_to_process = start_all_services(
	forms_services_mode=arguments.mode,
	data_directory=data_directory,
	extra_environment={"WORKERS": str(arguments.extraction_worker_count)},
)

if arguments.is_baseline_run:
	outage_seconds = 0
else:
	outage_seconds = arguments.outage_seconds
result = {
	"run": run_id,
	"mode": arguments.mode,
	"n": arguments.application_count,
	"workers": arguments.extraction_worker_count,
	"outage_seconds": outage_seconds,
	"restart_mailin": arguments.should_restart_mailin_service,
}
try:
	if not arguments.is_baseline_run:
		requests.post(f"{OCR_OUTAGE_SWITCH_URL}/down")
	upload_time = time.time()
	upload_response = upload_scans(scan_paths)
	uploaded_applications = upload_response.json()["applications"]
	application_ids = [
		application["application_id"]
		for application in uploaded_applications
		if application["application_id"]
	]
	result["uploaded"] = len(scan_paths)
	result["accepted"] = len(application_ids)
	print(f"uploaded {len(scan_paths)}, accepted {len(application_ids)} (HTTP {upload_response.status_code})")

	if arguments.is_baseline_run:
		measure_from_time = upload_time
		print("baseline: OCR up the whole time")
	else:
		time.sleep(min(5, arguments.outage_seconds / 2))
		result["status_during_outage"] = count_statuses_of_applications(application_ids)
		print("during outage:", result["status_during_outage"])
		if arguments.should_restart_mailin_service:
			restart_mailin_service()
			result["status_after_restart"] = count_statuses_of_applications(application_ids)
			print("after restart:", result["status_after_restart"])
		seconds_since_upload = time.time() - upload_time
		time.sleep(max(0, arguments.outage_seconds - seconds_since_upload))
		requests.post(f"{OCR_OUTAGE_SWITCH_URL}/up")
		measure_from_time = time.time()
		print("OCR back up")

	application_id_to_final_status_and_seconds = wait_for_final_statuses(
		application_ids=application_ids,
		measure_from_time=measure_from_time,
	)
	final_statuses = [status for status, _ in application_id_to_final_status_and_seconds.values()]
	seconds_to_final_status = [seconds for _, seconds in application_id_to_final_status_and_seconds.values()]
	lost_count = len(scan_paths) - len(application_id_to_final_status_and_seconds)
	within_target_count = sum(seconds <= arguments.target_seconds for seconds in seconds_to_final_status)
	result.update({
		"finished": len(application_id_to_final_status_and_seconds),
		"lost_or_unfinished": lost_count,
		"approved": final_statuses.count("approved"),
		"flagged_for_review": final_statuses.count("flagged_for_review"),
		"extraction_failed": final_statuses.count("extraction_failed"),
		"seconds_after_ocr_back": summarize_seconds(seconds_to_final_status),
		"within_target": within_target_count,
		"breaker_log": read_breaker_log_relative_to_upload(upload_time),
	})
	result["pass"] = lost_count == 0 and within_target_count == len(scan_paths)
finally:
	for service_process in service_name_to_process.values():
		stop_service(service_process)

results_directory = os.path.join(PROJECT_DIRECTORY, "results")
os.makedirs(results_directory, exist_ok=True)
with open(os.path.join(results_directory, f"{run_id}.json"), "w") as result_file:
	json.dump(result, result_file, indent=2)
print(json.dumps(result, indent=2))
if result["pass"]:
	print("PASS against the response measure")
else:
	print("FAIL against the response measure")
