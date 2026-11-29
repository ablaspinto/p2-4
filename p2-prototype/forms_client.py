"""Adapters for the three RIT Forms Services (DM, OCR, Parser).

Every call to the Forms Services goes through this file. The request shapes come from the
Services Investigation notebook. If your completed notebook used a different parameter or
response key, change it here (or in config.py) and nothing else needs to change.
"""
import ftplib
import io
import time

import requests

import config as C


class ServiceDown(Exception):
    """The service could not be reached or returned a server error. Retry later."""


class BadInput(Exception):
    """The service rejected this specific input. Retrying will not help."""


def _check(resp, service):
    if resp.status_code >= 500 or resp.status_code in (408, 429):
        raise ServiceDown(f"{service} returned HTTP {resp.status_code}")
    if resp.status_code >= 400:
        raise BadInput(f"{service} rejected the request: HTTP {resp.status_code} {resp.text[:200]}")
    return resp


def _call(service, method, url, **kw):
    kw.setdefault("timeout", C.HTTP_TIMEOUT)
    try:
        return _check(requests.request(method, url, **kw), service)
    except requests.RequestException as e:
        raise ServiceDown(f"{service} unreachable: {e.__class__.__name__}") from e


# ---------------- Document Management (DM) ----------------
def dm_list_files():
    r = _call("DM", "GET", C.DM_BASE + C.DM_LIST_PATH, headers={"Accept": "application/json"})
    data = r.json()
    if isinstance(data, dict):  # tolerate {"files": [...]} style responses
        data = next((v for v in data.values() if isinstance(v, list)), [])
    return [d if isinstance(d, str) else (d.get("name") or d.get("fileName") or d.get("_fileName") or str(d))
            for d in data]


def dm_download(filename):
    r = _call("DM", "GET", C.DM_BASE + C.DM_DOWNLOAD_PATH, params={C.DM_DOWNLOAD_PARAM: filename})
    content = r.content
    # The real DM can answer 200 even when the file is missing, so check it really is an image.
    if not (content.startswith(b"\x89PNG") or content.startswith(b"\xff\xd8")):
        raise BadInput(f"DM returned something that is not a PNG/JPEG for {filename}")
    return content


def dm_store(filename, data):
    """Store a newly uploaded scan in DM. Returns a note describing what happened."""
    if C.FORMS_MODE == "mock":
        _call("DM", "POST", C.DM_BASE + "/uploadfile", files={"file": (filename, data)})
        return "stored in DM (mock HTTP upload)"
    if C.DM_FTP_HOST:
        try:
            with ftplib.FTP(C.DM_FTP_HOST, timeout=C.HTTP_TIMEOUT) as ftp:
                ftp.login(C.DM_FTP_USER, C.DM_FTP_PASS)
                ftp.cwd(C.DM_FTP_DIR)
                ftp.storbinary(f"STOR {filename}", io.BytesIO(data))
            return "stored in DM over FTP"
        except (OSError, ftplib.Error) as e:
            raise ServiceDown(f"DM FTP upload failed: {e}") from e
    return "skipped: DM FTP not configured (image kept in Mail-in raw store)"


# ---------------- OCR ----------------
def _monitor_name(js):
    if isinstance(js, str):
        return js
    if isinstance(js, dict):
        for k in ("_fileName", "fileName", "_filename", "filename", "_filePath", "filePath", "_file", "file"):
            if isinstance(js.get(k), str) and js[k]:
                return js[k]
        for v in js.values():
            if isinstance(v, str) and v:
                return v
    raise BadInput(f"OCR async response had no file name to monitor: {str(js)[:200]}")


def ocr_extract(filename, data):
    """Submit the image with processfileasync, then poll GetProcessedFile until the text is ready."""
    r = _call("OCR", "POST", C.OCR_BASE + C.OCR_ASYNC_PATH, files={"file": (filename, data)})
    job = _monitor_name(r.json())
    deadline = time.time() + C.OCR_MAX_WAIT_SECONDS
    while time.time() < deadline:
        js = _call("OCR", "GET", C.OCR_BASE + C.OCR_RESULT_PATH, params={"filename": job}).json()
        if js.get("_fileReady"):
            return js.get("_fileData") or ""
        time.sleep(C.OCR_POLL_SECONDS)
    raise ServiceDown(f"OCR did not finish {job} within {C.OCR_MAX_WAIT_SECONDS}s")


# ---------------- Parser ----------------
def parser_read_form(text, name="ocr.txt"):
    """Send OCR text to ReadForm and return {label: value}."""
    r = _call("Parser", "POST", C.PARSER_BASE + C.PARSER_READFORM_PATH,
              files={"file": (name, text.encode("utf-8"), "text/plain")})
    js = r.json()
    if isinstance(js, list):  # tolerate [{"name":..,"value":..}] style responses
        return {str(i.get("name") or i.get("_name") or i.get("key")): str(i.get("value") or i.get("_value") or "")
                for i in js if isinstance(i, dict)}
    if isinstance(js, dict):
        return {str(k): ("" if v is None else str(v)) for k, v in js.items()}
    raise BadInput("Parser returned an unexpected response")
