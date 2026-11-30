import logging
import time

import requests
from flask import Flask, Response, jsonify, request

import config

FORWARDED_HEADER_NAMES = ("content-type", "accept")

app = Flask(__name__)
outage_state = {"down": False, "changed_at": time.time()}

@app.post("/_fault/<mode>")
def switch_ocr_outage(mode):
	outage_state["down"] = mode == "down"
	outage_state["changed_at"] = time.time()
	return jsonify(outage_state)

@app.get("/_fault/status")
def get_outage_state():
	return jsonify(outage_state)

@app.route("/<path:path>", methods=["GET", "POST"])
def forward_to_ocr(path):
	if outage_state["down"]:
		return jsonify(error="OCR Service unavailable (simulated outage)"), 503
	forwarded_headers = {
		header_name: header_value
		for header_name, header_value in request.headers
		if header_name.lower() in FORWARDED_HEADER_NAMES
	}
	try:
		ocr_response = requests.request(
			request.method,
			f"{config.OCR_SERVICE_URL}/{path}",
			params=request.args,
			data=request.get_data(),
			timeout=config.HTTP_TIMEOUT_SECONDS,
			headers=forwarded_headers,
		)
	except requests.RequestException as error:
		error_type = error.__class__.__name__
		return jsonify(error=f"upstream OCR unreachable: {error_type}"), 502
	return Response(
		ocr_response.content,
		ocr_response.status_code,
		content_type=ocr_response.headers.get("Content-Type"),
	)

if __name__ == "__main__":
	logging.getLogger("werkzeug").setLevel(logging.WARNING)
	app.run(port=config.OCR_OUTAGE_SWITCH_PORT, threaded=True)
