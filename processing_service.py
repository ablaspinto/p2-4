"""Application Processing Service (Group 2 design, built in house).

Subscribes to applications.extracted, maps Parser labels to the standard fields, gives each field a
confidence score, saves the application, then approves it or flags it for an Application Reviewer.
Owns its own database (Group 2: database per service)."""
import json
import logging
import os
import re
import sqlite3
import threading
from contextlib import contextmanager
import time

from flask import Flask, jsonify

import bus
import config as C

log = logging.getLogger("processing")
DB = os.path.join(C.DATA_DIR, "processing.db")
app = Flask(__name__)

EMAIL = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")
NOISE = re.compile(r"[|~§¦#_^`{}\[\]<>\\]")


def _open():
    c = sqlite3.connect(DB, timeout=30, isolation_level=None)
    c.row_factory = sqlite3.Row
    c.execute("PRAGMA journal_mode=WAL")
    return c


@contextmanager
def db():
    c = _open()
    try:
        yield c
    finally:
        c.close()


def init_db():
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS applications(
            id TEXT PRIMARY KEY, channel TEXT, status TEXT, fields TEXT, scores TEXT, reasons TEXT,
            received_at REAL, extracted_at REAL, processed_at REAL)""")


def map_fields(labels):
    out = {}
    lower = {k.strip().lower().rstrip(":"): v.strip() for k, v in labels.items()}
    for field, aliases in C.FIELD_ALIASES.items():
        for a in aliases:
            if lower.get(a):
                out[field] = lower[a]
                break
    return out


def valid(field, v):
    digits = re.sub(r"\D", "", v)
    return {
        "name": lambda: len(v.split()) >= 2 and all(re.fullmatch(r"[A-Za-z.'-]+", w) for w in v.split()),
        "email": lambda: bool(EMAIL.match(v)),
        "phone": lambda: len(digits) in (10, 11) and not re.search(r"[A-Za-z]", v),
        "address": lambda: bool(re.search(r"\d", v)) and bool(re.search(r"[A-Za-z]{3,}", v)),
    }.get(field, lambda: len(v) >= 2)()


def score(fields):
    scores, reasons = {}, {}
    for f in C.REQUIRED_FIELDS + C.OPTIONAL_FIELDS:
        v = fields.get(f, "")
        if not v:
            s, why = 0.0, "missing"
        elif not valid(f, v):
            s, why = 0.45, "does not match expected format"
        else:
            s, why = 0.95, None
        if v and len(NOISE.findall(v)) / max(len(v), 1) > 0.05:
            s, why = s - 0.3, "OCR noise characters"
        scores[f] = round(max(s, 0.0), 2)
        if why:
            reasons[f] = why
    return scores, reasons


def handle(event):
    fields = map_fields(event.get("labels") or {})
    scores, reasons = score(fields)
    low = [f for f in C.REQUIRED_FIELDS if scores[f] < C.CONFIDENCE_THRESHOLD]
    status = "flagged_for_review" if low else "approved"
    with db() as c:  # INSERT OR IGNORE: a redelivered event can't create a second record
        c.execute("INSERT OR IGNORE INTO applications VALUES(?,?,?,?,?,?,?,?,?)",
                  (event["application_id"], event["channel"], status, json.dumps(fields), json.dumps(scores),
                   json.dumps({f: reasons[f] for f in reasons}), event["received_at"], event["extracted_at"],
                   time.time()))
    if status == "approved":
        bus.publish("applications.approved", {"application_id": event["application_id"]},
                    message_id=event["application_id"] + ":approved")
    log.info("%s -> %s %s", event["application_id"], status, low or "")


def consumer():
    while True:
        try:
            msg = bus.receive("applications.extracted")
            if not msg:
                time.sleep(0.2)
                continue
            mid, event = msg
            handle(event)
            bus.ack(mid)
        except Exception:
            log.exception("consumer error")
            time.sleep(1)


@app.get("/applications/<app_id>")
def get_app(app_id):
    with db() as c:
        r = c.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone()
    if not r:
        return jsonify(error="not found"), 404
    d = dict(r)
    for k in ("fields", "scores", "reasons"):
        d[k] = json.loads(d[k])
    return jsonify(d)


@app.get("/applications")
def list_apps():
    with db() as c:
        return jsonify([dict(r) for r in c.execute("SELECT id, status, processed_at FROM applications")])


@app.get("/health")
def health():
    return jsonify(ok=True)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s processing %(message)s")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    init_db()
    threading.Thread(target=consumer, daemon=True).start()
    app.run(port=C.PROCESSING_PORT, threaded=True)
