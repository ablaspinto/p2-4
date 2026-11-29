"""Mock RIT Forms Services (DM, OCR, Parser) with the same endpoints the real services expose,
for running and measuring the prototype without access to seappserver1.

The mock OCR can't read pixels, so the sample images carry their text in a PNG text chunk
("ocr_text"), and the mock OCR returns that after MOCK_OCR_DELAY seconds, like the real async API."""
import io
import os
import threading
import time
import uuid

from flask import Flask, jsonify, request, send_file
from PIL import Image

import config as C

app = Flask(__name__)
DM_DIR = os.path.join(C.DATA_DIR, "mock_dm")
JOBS = {}
LOCK = threading.Lock()


# ---------- DM ----------
@app.get("/dmservice/api/listfiles")
def listfiles():
    os.makedirs(DM_DIR, exist_ok=True)
    return jsonify(sorted(os.listdir(DM_DIR)))


@app.get("/dmservice/api/downloadfile")
def downloadfile():
    path = os.path.join(DM_DIR, os.path.basename(request.args.get("filename", "")))
    if not os.path.isfile(path):
        return "", 200  # like the real DM: success code with nothing useful in it
    return send_file(path)


@app.post("/dmservice/api/uploadfile")
def uploadfile():  # mock-only stand-in for the real DM's FTP upload
    os.makedirs(DM_DIR, exist_ok=True)
    f = request.files["file"]
    f.save(os.path.join(DM_DIR, os.path.basename(f.filename)))
    return jsonify(ok=True)


# ---------- OCR ----------
def _ocr(data):
    try:
        return Image.open(io.BytesIO(data)).info.get("ocr_text", "")
    except Exception:
        return None


@app.post("/ocrservice/api/processfileasync")
def processfileasync():
    text = _ocr(request.files["file"].read())
    if text is None:
        return jsonify(error="only PNG and JPEG are supported"), 400
    name = f"{uuid.uuid4().hex}.txt"
    with LOCK:
        JOBS[name] = (time.time() + C.MOCK_OCR_DELAY, text)
    return jsonify(_fileName=name)


@app.get("/OCRService/api/GetProcessedFile")
def getprocessedfile():
    with LOCK:
        job = JOBS.get(request.args.get("filename", ""))
    if not job or time.time() < job[0]:
        return jsonify(_fileReady=False, _fileData="")
    return jsonify(_fileReady=True, _fileData=job[1])


# ---------- Parser ----------
@app.post("/parserservice/api/readform")
def readform():
    text = request.files["file"].read().decode("utf-8", "replace")
    out = {}
    for line in text.splitlines():
        if ":" in line:
            k, v = line.split(":", 1)
            out[k.strip()] = v.strip()
    return jsonify(out)


if __name__ == "__main__":
    import logging
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    app.run(port=C.MOCK_FORMS_PORT, threaded=True)
