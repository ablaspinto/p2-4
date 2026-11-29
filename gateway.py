"""API Gateway stand-in (Group 2 uses AWS API Gateway). Checks the caller's key, routes
requests to the right service, and serves the Scan / Mail-in UI."""
import requests
from flask import Flask, Response, jsonify, request, send_from_directory

import config as C

app = Flask(__name__, static_folder="static")
TERMINAL = {"approved", "flagged_for_review", "extraction_failed"}


@app.before_request
def auth():
    if request.path.startswith("/api/") and request.headers.get("X-Api-Key") != C.OPERATOR_API_KEY:
        return jsonify(error="unauthorized"), 401


def forward(method, url, **kw):
    try:
        r = requests.request(method, url, timeout=30, **kw)
        return Response(r.content, r.status_code, content_type=r.headers.get("Content-Type"))
    except requests.RequestException:
        return jsonify(error="service unavailable"), 503


@app.get("/")
def ui():
    return send_from_directory("static", "index.html")


@app.post("/api/scans")
def scans():
    files = [("files", (f.filename, f.read(), f.mimetype)) for f in request.files.getlist("files")]
    return forward("POST", C.MAILIN_URL + "/applications", files=files, data=request.form)


@app.get("/api/dm/files")
def dm_files():
    return forward("GET", C.MAILIN_URL + "/dm/files")


@app.post("/api/scans/import-from-dm")
def import_dm():
    return forward("POST", C.MAILIN_URL + "/applications/import-from-dm", json=request.json)


@app.get("/api/applications/<app_id>")
def status(app_id):
    """One status per application: the processing result if there is one, otherwise the intake status."""
    try:
        p = requests.get(f"{C.PROCESSING_URL}/applications/{app_id}", timeout=5)
        if p.status_code == 200:
            return jsonify(p.json())
    except requests.RequestException:
        pass
    return forward("GET", f"{C.MAILIN_URL}/applications/{app_id}")


@app.get("/health")
def health():
    return jsonify(ok=True)


if __name__ == "__main__":
    import logging
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    app.run(port=C.GATEWAY_PORT, threaded=True)
