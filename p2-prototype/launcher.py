"""Start/stop the prototype's processes (used by run_all.py and measure_qa.py)."""
import os
import subprocess
import sys
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))
SERVICES = {  # name: (script, health url env-port default)
    "mock_forms": ("mock_forms.py", "http://127.0.0.1:8201/dmservice/api/listfiles"),
    "ocr_proxy": ("fault_proxy.py", "http://127.0.0.1:8202/_fault/status"),
    "mailin": ("mailin_service.py", "http://127.0.0.1:8101/health"),
    "processing": ("processing_service.py", "http://127.0.0.1:8102/health"),
    "gateway": ("gateway.py", "http://127.0.0.1:8000/health"),
}


def start(name, env):
    script, health = SERVICES[name]
    log_dir = os.path.join(env["DATA_DIR"], "logs")
    os.makedirs(log_dir, exist_ok=True)
    out = open(os.path.join(log_dir, f"{name}.log"), "a")
    p = subprocess.Popen([sys.executable, os.path.join(HERE, script)], cwd=HERE, env=env,
                         stdout=out, stderr=subprocess.STDOUT)
    wait_healthy(health)
    return p


def wait_healthy(url, timeout=20):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if requests.get(url, timeout=1).status_code < 500:
                return
        except requests.RequestException:
            pass
        time.sleep(0.2)
    raise RuntimeError(f"{url} did not come up")


def stop(p):
    p.terminate()
    try:
        p.wait(5)
    except subprocess.TimeoutExpired:
        p.kill()


def start_all(mode, data_dir, extra_env=None):
    env = dict(os.environ, FORMS_MODE=mode, DATA_DIR=data_dir, PYTHONUNBUFFERED="1", **(extra_env or {}))
    names = (["mock_forms"] if mode == "mock" else []) + ["ocr_proxy", "mailin", "processing", "gateway"]
    return env, {n: start(n, env) for n in names}
