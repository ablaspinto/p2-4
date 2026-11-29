"""OCR outage switch. Sits between the Mail-in Service and the OCR Service (mock or real RIT)
and forwards every request, unless the outage is switched on, in which case it answers 503.

  curl -X POST http://127.0.0.1:8202/_fault/down    # OCR goes down
  curl -X POST http://127.0.0.1:8202/_fault/up      # OCR comes back
"""
import time

import requests
from flask import Flask, Response, jsonify, request

import config as C

app = Flask(__name__)
STATE = {"down": False, "changed_at": time.time()}


@app.post("/_fault/<mode>")
def toggle(mode):
    STATE["down"] = mode == "down"
    STATE["changed_at"] = time.time()
    return jsonify(STATE)


@app.get("/_fault/status")
def status():
    return jsonify(STATE)


@app.route("/<path:path>", methods=["GET", "POST"])
def proxy(path):
    if STATE["down"]:
        return jsonify(error="OCR Service unavailable (simulated outage)"), 503
    try:
        r = requests.request(request.method, f"{C.OCR_UPSTREAM}/{path}", params=request.args,
                             data=request.get_data(), timeout=C.HTTP_TIMEOUT,
                             headers={k: v for k, v in request.headers if k.lower() in ("content-type", "accept")})
    except requests.RequestException as e:
        return jsonify(error=f"upstream OCR unreachable: {e.__class__.__name__}"), 502
    return Response(r.content, r.status_code, content_type=r.headers.get("Content-Type"))


if __name__ == "__main__":
    import logging
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    app.run(port=C.OCR_PROXY_PORT, threaded=True)
