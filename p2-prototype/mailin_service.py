"""Mail-in Service (Group 2 design, built in house).

Receives scans, keeps the raw image in its own store, runs each one through DM -> OCR -> Parser,
then publishes the extracted application to the Message Bus.

Tactics implemented for the QA scenario (Group 2's mitigation: "stop calling a service that is down
and add the jobs to a queue"):
  * Durable job queue: an upload is committed to disk with status waiting_for_extraction before the
    operator gets a response, so nothing is lost if a Forms Service or this service goes down.
  * Circuit breaker per Forms Service: after BREAKER_FAILURES failures we stop calling it, then send
    one probe every BREAKER_OPEN_SECONDS until it answers again.
  * Transactional outbox: the "extracted" status and the event are written in one transaction, then
    relayed to the bus, so a crash can't leave an application extracted but never published.
"""
import json
import logging
import os
import sqlite3
import threading
from contextlib import contextmanager
import time
import uuid

from flask import Flask, jsonify, request

import bus
import config as C
import forms_client as fc

log = logging.getLogger("mailin")
DB = os.path.join(C.DATA_DIR, "mailin.db")
RAW_DIR = os.path.join(C.DATA_DIR, "mailin_raw")
app = Flask(__name__)


# ---------------- storage ----------------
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
    os.makedirs(RAW_DIR, exist_ok=True)
    with db() as c:
        c.execute("""CREATE TABLE IF NOT EXISTS applications(
            id TEXT PRIMARY KEY, batch_id TEXT, filename TEXT, source TEXT, received_at REAL,
            status TEXT, attempts INTEGER DEFAULT 0, last_error TEXT, dm_note TEXT,
            dm_done INTEGER DEFAULT 0, ocr_text TEXT, fields TEXT, extracted_at REAL, lease_until REAL)""")
        c.execute("""CREATE TABLE IF NOT EXISTS outbox(
            id TEXT PRIMARY KEY, topic TEXT, payload TEXT, created_at REAL, relayed INTEGER DEFAULT 0)""")
        c.execute("""CREATE TABLE IF NOT EXISTS breaker_log(at REAL, service TEXT, state TEXT)""")
        # Crash recovery: jobs that were mid-extraction when we stopped go back to the queue.
        n = c.execute("UPDATE applications SET status='waiting_for_extraction', lease_until=NULL "
                      "WHERE status='extracting'").rowcount
        if n:
            log.warning("recovered %d in-flight jobs after restart", n)


# ---------------- circuit breaker ----------------
class CircuitBreaker:
    def __init__(self, name):
        self.name, self.state, self.failures, self.opened_at = name, "closed", 0, 0.0
        self.probe_in_flight = False
        self.lock = threading.Lock()

    def _set(self, state):
        if state != self.state:
            self.state = state
            log.warning("circuit %s -> %s", self.name, state)
            with db() as c:
                c.execute("INSERT INTO breaker_log VALUES(?,?,?)", (time.time(), self.name, state))

    def allow(self):
        with self.lock:
            if self.state == "closed":
                return True
            if self.state == "open" and time.time() - self.opened_at >= C.BREAKER_OPEN_SECONDS:
                self._set("half_open")
            if self.state == "half_open" and not self.probe_in_flight:
                self.probe_in_flight = True   # exactly one probe at a time
                return True
            return False

    def success(self):
        with self.lock:
            self.failures, self.probe_in_flight = 0, False
            self._set("closed")

    def failure(self):
        with self.lock:
            self.probe_in_flight = False
            self.failures += 1
            if self.state == "half_open" or self.failures >= C.BREAKER_FAILURES:
                self.opened_at = time.time()
                self._set("open")

    def release(self):  # a granted call that never happened
        with self.lock:
            self.probe_in_flight = False


breakers = {s: CircuitBreaker(s) for s in ("DM", "OCR", "Parser")}


class CircuitOpen(Exception):
    pass


def guarded(service, fn, *args):
    br = breakers[service]
    if not br.allow():
        raise CircuitOpen(service)
    try:
        out = fn(*args)
    except fc.ServiceDown:
        br.failure()
        raise
    except BaseException:
        br.release()
        raise
    br.success()
    return out


# ---------------- intake ----------------
def accept_scan(filename, data, source, batch_id):
    if not (data.startswith(b"\x89PNG") or data.startswith(b"\xff\xd8")):
        return None, "OCR only accepts PNG or JPEG"
    app_id = "APP-" + uuid.uuid4().hex[:10].upper()
    path = os.path.join(RAW_DIR, app_id + os.path.splitext(filename)[1].lower())
    with open(path, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    with db() as c:
        c.execute("INSERT INTO applications(id, batch_id, filename, source, received_at, status) "
                  "VALUES(?,?,?,?,?, 'waiting_for_extraction')",
                  (app_id, batch_id, filename, source, time.time()))
    return app_id, None


@app.post("/applications")
def upload():
    batch_id = request.form.get("batch_id") or ("BATCH-" + uuid.uuid4().hex[:6].upper())
    out = []
    for f in request.files.getlist("files"):
        app_id, err = accept_scan(f.filename, f.read(), "upload", batch_id)
        out.append({"filename": f.filename, "application_id": app_id, "error": err})
    return jsonify(batch_id=batch_id, applications=out), 202


@app.post("/applications/import-from-dm")
def import_from_dm():
    """Pull existing scans out of DM (used with the real services, where test images live in DM)."""
    names = (request.json or {}).get("filenames") or []
    batch_id = "BATCH-" + uuid.uuid4().hex[:6].upper()
    out = []
    for name in names:
        try:
            data = guarded("DM", fc.dm_download, name)
            app_id, err = accept_scan(name, data, "dm", batch_id)
            if app_id:
                with db() as c:
                    c.execute("UPDATE applications SET dm_done=1, dm_note='already in DM' WHERE id=?", (app_id,))
        except (fc.ServiceDown, fc.BadInput, CircuitOpen) as e:
            app_id, err = None, str(e)
        out.append({"filename": name, "application_id": app_id, "error": err})
    return jsonify(batch_id=batch_id, applications=out), 202


@app.get("/dm/files")
def dm_files():
    try:
        return jsonify(files=guarded("DM", fc.dm_list_files))
    except (fc.ServiceDown, CircuitOpen, fc.BadInput) as e:
        return jsonify(error=str(e)), 503


@app.get("/applications/<app_id>")
def get_app(app_id):
    with db() as c:
        r = c.execute("SELECT * FROM applications WHERE id=?", (app_id,)).fetchone()
    if not r:
        return jsonify(error="not found"), 404
    d = dict(r)
    d.pop("ocr_text", None)
    d["fields"] = json.loads(d["fields"]) if d["fields"] else None
    return jsonify(d)


@app.get("/applications")
def list_apps():
    with db() as c:
        rows = c.execute("SELECT id, status, attempts, received_at, extracted_at FROM applications").fetchall()
    return jsonify([dict(r) for r in rows])


@app.get("/health")
def health():
    with db() as c:
        counts = dict(c.execute("SELECT status, COUNT(*) FROM applications GROUP BY status").fetchall())
        log_rows = [dict(zip(("at", "service", "state"), r))
                    for r in c.execute("SELECT * FROM breaker_log ORDER BY at").fetchall()]
    return jsonify(ok=True, circuits={k: b.state for k, b in breakers.items()},
                   queue=counts, breaker_log=log_rows)


# ---------------- extraction worker ----------------
def claim_job():
    c = _open()
    try:
        c.execute("BEGIN IMMEDIATE")
        now = time.time()
        r = c.execute("SELECT * FROM applications WHERE status='waiting_for_extraction' "
                      "OR (status='extracting' AND lease_until < ?) ORDER BY received_at LIMIT 1",
                      (now,)).fetchone()
        if r:
            c.execute("UPDATE applications SET status='extracting', lease_until=? WHERE id=?",
                      (now + C.LEASE_SECONDS, r["id"]))
        c.execute("COMMIT")
        return dict(r) if r else None
    finally:
        c.close()


def requeue(app_id, error, count_attempt=True):
    with db() as c:
        c.execute("UPDATE applications SET status='waiting_for_extraction', lease_until=NULL, last_error=?, "
                  f"attempts=attempts+{1 if count_attempt else 0} WHERE id=?", (error, app_id))


def process(job):
    app_id = job["id"]
    path = next(os.path.join(RAW_DIR, f) for f in os.listdir(RAW_DIR) if f.startswith(app_id))
    data = open(path, "rb").read()
    dm_name = app_id + os.path.splitext(path)[1]

    if not job["dm_done"]:
        note = guarded("DM", fc.dm_store, dm_name, data)
        with db() as c:
            c.execute("UPDATE applications SET dm_done=1, dm_note=? WHERE id=?", (note, app_id))

    text = guarded("OCR", fc.ocr_extract, dm_name, data)
    labels = guarded("Parser", fc.parser_read_form, text, app_id + ".txt")

    event = {"type": "ApplicationExtracted", "application_id": app_id, "channel": "mail-in",
             "batch_id": job["batch_id"], "received_at": job["received_at"], "extracted_at": time.time(),
             "source_file": job["filename"], "dm_file": dm_name, "labels": labels, "ocr_text": text}
    with db() as c:  # status change + event in ONE transaction (outbox)
        c.execute("BEGIN")
        c.execute("UPDATE applications SET status='extracted', ocr_text=?, fields=?, extracted_at=?, "
                  "lease_until=NULL, last_error=NULL WHERE id=?",
                  (text, json.dumps(labels), event["extracted_at"], app_id))
        c.execute("INSERT INTO outbox(id, topic, payload, created_at) VALUES(?,?,?,?)",
                  (app_id + ":extracted", "applications.extracted", json.dumps(event), time.time()))
        c.execute("COMMIT")


def worker(n):
    while True:
        job = claim_job()
        if not job:
            time.sleep(0.2)
            continue
        try:
            process(job)
            log.info("worker %d extracted %s", n, job["id"])
        except CircuitOpen as e:
            requeue(job["id"], f"waiting: {e} circuit open", count_attempt=False)
            time.sleep(0.5)
        except fc.ServiceDown as e:
            requeue(job["id"], str(e))
            time.sleep(0.2)
        except fc.BadInput as e:
            with db() as c:
                c.execute("UPDATE applications SET status='extraction_failed', last_error=?, lease_until=NULL "
                          "WHERE id=?", (str(e), job["id"]))
        except Exception as e:  # never lose a job to an unexpected bug
            log.exception("unexpected error")
            requeue(job["id"], f"unexpected: {e}")
            time.sleep(1)


def outbox_relay():
    while True:
        try:
            with db() as c:
                rows = c.execute("SELECT * FROM outbox WHERE relayed=0 ORDER BY created_at LIMIT 50").fetchall()
            for r in rows:
                bus.publish(r["topic"], json.loads(r["payload"]), message_id=r["id"])
                with db() as c:
                    c.execute("UPDATE outbox SET relayed=1 WHERE id=?", (r["id"],))
        except Exception:
            log.exception("outbox relay error")
        time.sleep(0.2)


def start_background():
    for i in range(C.WORKERS):
        threading.Thread(target=worker, args=(i,), daemon=True).start()
    threading.Thread(target=outbox_relay, daemon=True).start()


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(asctime)s mailin %(message)s")
    logging.getLogger("werkzeug").setLevel(logging.WARNING)
    init_db()
    start_background()
    app.run(port=C.MAILIN_PORT, threaded=True)
