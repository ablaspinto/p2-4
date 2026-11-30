import io
import logging
import os
import threading
import time
import uuid

from flask import Flask, jsonify, request, send_file
from PIL import Image

import config

app = Flask(__name__)
MOCK_DM_DIRECTORY = os.path.join(config.DATA_DIRECTORY, "mock_dm")
output_file_name_to_ready_time_and_text = {}
output_files_lock = threading.Lock()

@app.get("/dmservice/api/listfiles")
def list_files():
	os.makedirs(MOCK_DM_DIRECTORY, exist_ok=True)
	return jsonify(sorted(os.listdir(MOCK_DM_DIRECTORY)))

@app.get("/dmservice/api/downloadfile")
def download_file():
	file_name = os.path.basename(request.args.get("filename", ""))
	file_path = os.path.join(MOCK_DM_DIRECTORY, file_name)
	if not os.path.isfile(file_path):
		# Matches the real DM, which answers success with nothing useful in it.
		return "", 200
	return send_file(file_path)

@app.post("/dmservice/api/uploadfile")
def upload_file_in_place_of_ftp():
	os.makedirs(MOCK_DM_DIRECTORY, exist_ok=True)
	uploaded_file = request.files["file"]
	uploaded_file.save(os.path.join(MOCK_DM_DIRECTORY, os.path.basename(uploaded_file.filename)))
	return jsonify(ok=True)

def read_hidden_ocr_text_of_scan(scan_data):
	"""Return the text hidden in the sample scan's ocr_text PNG chunk, or None when the data is not an image."""
	try:
		return Image.open(io.BytesIO(scan_data)).info.get("ocr_text", "")
	except Exception:
		return None

@app.post("/ocrservice/api/processfileasync")
def process_file_async():
	ocr_text = read_hidden_ocr_text_of_scan(request.files["file"].read())
	if ocr_text is None:
		return jsonify(error="only PNG and JPEG are supported"), 400
	output_file_name = f"{uuid.uuid4().hex}.txt"
	ready_time = time.time() + config.MOCK_OCR_DELAY_SECONDS
	with output_files_lock:
		output_file_name_to_ready_time_and_text[output_file_name] = (ready_time, ocr_text)
	return jsonify(_outputFilePath=output_file_name)

@app.get("/OCRService/api/GetProcessedFile")
def get_processed_file():
	with output_files_lock:
		output_file = output_file_name_to_ready_time_and_text.get(request.args.get("filename", ""))
	if not output_file:
		return jsonify(_fileReady=False, _fileData="")
	ready_time, ocr_text = output_file
	if time.time() < ready_time:
		return jsonify(_fileReady=False, _fileData="")
	return jsonify(_fileReady=True, _fileData=ocr_text)

@app.post("/parserservice/api/readform")
def read_form():
	ocr_text = request.files["file"].read().decode("utf-8", "replace")
	parsed_fields = []
	for line in ocr_text.splitlines():
		if ":" in line:
			parsed_field_name, value = line.split(":", 1)
			parsed_fields.append({"fieldName": parsed_field_name.strip(), "fieldValue": value.strip()})
	return jsonify(allFields=parsed_fields)

if __name__ == "__main__":
	logging.getLogger("werkzeug").setLevel(logging.WARNING)
	app.run(port=config.MOCK_FORMS_SERVICES_PORT, threaded=True)
