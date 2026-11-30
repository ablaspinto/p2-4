import logging

import requests
from flask import Flask, Response, jsonify, request, send_from_directory

import config

app = Flask(__name__, static_folder="static")

@app.before_request
def require_scan_operator_api_key():
	is_api_request = request.path.startswith("/api/")
	if is_api_request and request.headers.get("X-Api-Key") != config.SCAN_OPERATOR_API_KEY:
		return jsonify(error="unauthorized"), 401

def forward_request(*, method, url, **request_options):
	try:
		response = requests.request(method, url, timeout=30, **request_options)
	except requests.RequestException:
		return jsonify(error="service unavailable"), 503
	return Response(
		response.content,
		response.status_code,
		content_type=response.headers.get("Content-Type"),
	)

@app.get("/")
def serve_scan_mailin_ui():
	return send_from_directory("static", "index.html")

@app.post("/api/scans")
def upload_scans():
	files = [
		("files", (uploaded_scan.filename, uploaded_scan.read(), uploaded_scan.mimetype))
		for uploaded_scan in request.files.getlist("files")
	]
	return forward_request(
		method="POST",
		url=config.MAILIN_SERVICE_URL + "/applications",
		files=files,
		data=request.form,
	)

@app.get("/api/dm/files")
def get_dm_files():
	return forward_request(method="GET", url=config.MAILIN_SERVICE_URL + "/dm/files")

@app.post("/api/scans/import-from-dm")
def import_scans_from_dm():
	return forward_request(
		method="POST",
		url=config.MAILIN_SERVICE_URL + "/applications/import-from-dm",
		json=request.json,
	)

@app.get("/api/applications/<application_id>")
def get_application_status(application_id):
	"""Return the Application Processing Service's result if there is one, otherwise the Mail-in Service's status."""
	try:
		processing_response = requests.get(
			f"{config.APPLICATION_PROCESSING_SERVICE_URL}/applications/{application_id}",
			timeout=5,
		)
		if processing_response.status_code == 200:
			return jsonify(processing_response.json())
	except requests.RequestException:
		pass
	return forward_request(method="GET", url=f"{config.MAILIN_SERVICE_URL}/applications/{application_id}")

@app.get("/health")
def get_health():
	return jsonify(ok=True)

if __name__ == "__main__":
	logging.getLogger("werkzeug").setLevel(logging.WARNING)
	app.run(port=config.API_GATEWAY_PORT, threaded=True)
