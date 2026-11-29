"""Measure the prototype against the QA scenario.

Source: OCR Service | Stimulus: OCR becomes unavailable while applications are uploaded
Artifact: Mail-in Service | Environment: normal operation
Response: stop calling OCR, queue each application, finish without re-upload once OCR is back
Response measure: 0 applications lost; all approved or flagged within 60 s of OCR coming back

  python measure_qa.py                       # 20 applications, 30 s outage, mock services
  python measure_qa.py --restart-mailin      # also kill + restart the Mail-in Service mid-outage
  python measure_qa.py --mode real --n 10    # against the RIT Forms Services
"""
import argparse
import glob
import json
import os
import shutil
import statistics
import subprocess
import sys
import time

import requests

import launcher

GW = "http://127.0.0.1:8000"
PROXY = "http://127.0.0.1:8202/_fault"
KEY = {"X-Api-Key": "scan-operator-demo-key"}
TERMINAL = {"approved", "flagged_for_review", "extraction_failed"}

ap = argparse.ArgumentParser()
ap.add_argument("--mode", choices=["mock", "real"], default="mock")
ap.add_argument("--n", type=int, default=20)
ap.add_argument("--outage", type=float, default=30, help="seconds OCR stays down")
ap.add_argument("--restart-mailin", action="store_true")
ap.add_argument("--no-outage", action="store_true", help="baseline run with OCR up the whole time")
ap.add_argument("--workers", type=int, default=2)
ap.add_argument("--label", default="")
ap.add_argument("--target", type=float, default=60.0)
args = ap.parse_args()

here = launcher.HERE
run_id = time.strftime("%Y%m%d-%H%M%S") + (f"-{args.label}" if args.label else "")
data_dir = os.path.join(here, "data", "runs", run_id)
shutil.rmtree(data_dir, ignore_errors=True)
samples = os.path.join(here, "samples")
if len(glob.glob(os.path.join(samples, "*.png"))) < args.n:
    subprocess.run([sys.executable, os.path.join(here, "make_samples.py"), samples, str(args.n)], check=True)
files = sorted(glob.glob(os.path.join(samples, "*.png")))[: args.n]

env, procs = launcher.start_all(args.mode, data_dir, {"WORKERS": str(args.workers)})


def status(app_id):
    try:
        return requests.get(f"{GW}/api/applications/{app_id}", headers=KEY, timeout=5).json().get("status")
    except requests.RequestException:
        return None


result = {"run": run_id, "mode": args.mode, "n": args.n, "workers": args.workers,
          "outage_seconds": 0 if args.no_outage else args.outage, "restart_mailin": args.restart_mailin}
try:
    if not args.no_outage:
        requests.post(f"{PROXY}/down")
    t_upload = time.time()
    r = requests.post(f"{GW}/api/scans", headers=KEY, data={"batch_id": "QA-BATCH"},
                      files=[("files", (os.path.basename(f), open(f, "rb").read(), "image/png")) for f in files])
    apps = r.json()["applications"]
    ids = [a["application_id"] for a in apps if a["application_id"]]
    result["uploaded"], result["accepted"] = len(files), len(ids)
    print(f"uploaded {len(files)}, accepted {len(ids)} (HTTP {r.status_code})")

    if not args.no_outage:
        time.sleep(min(5, args.outage / 2))
        during = [status(i) for i in ids]
        result["status_during_outage"] = {s: during.count(s) for s in set(during)}
        print("during outage:", result["status_during_outage"])
        if args.restart_mailin:
            launcher.stop(procs["mailin"])
            print("Mail-in Service killed")
            time.sleep(2)
            procs["mailin"] = launcher.start("mailin", env)
            print("Mail-in Service restarted")
            after = [status(i) for i in ids]
            result["status_after_restart"] = {s: after.count(s) for s in set(after)}
            print("after restart:", result["status_after_restart"])
        time.sleep(max(0, args.outage - (time.time() - t_upload)))
        requests.post(f"{PROXY}/up")
    t0 = time.time()  # OCR back (or upload time for the baseline)
    if args.no_outage:
        t0 = t_upload
    print("OCR back up" if not args.no_outage else "baseline: OCR up the whole time")

    done = {}
    deadline = t0 + 180
    while len(done) < len(ids) and time.time() < deadline:
        for i in ids:
            if i not in done:
                s = status(i)
                if s in TERMINAL:
                    done[i] = (s, time.time() - t0)
        time.sleep(0.25)

    times = [t for _, t in done.values()]
    finals = [s for s, _ in done.values()]
    lost = len(files) - len(done)
    h = requests.get("http://127.0.0.1:8101/health").json()
    result.update({
        "finished": len(done), "lost_or_unfinished": lost,
        "approved": finals.count("approved"), "flagged_for_review": finals.count("flagged_for_review"),
        "extraction_failed": finals.count("extraction_failed"),
        "seconds_after_ocr_back": {"min": round(min(times), 1), "avg": round(statistics.mean(times), 1),
                                   "max": round(max(times), 1)} if times else None,
        "within_target": sum(t <= args.target for t in times),
        "breaker_log": [{"t_from_upload": round(b["at"] - t_upload, 1), "service": b["service"], "state": b["state"]}
                        for b in h["breaker_log"]],
    })
    result["pass"] = lost == 0 and result["within_target"] == len(files)
finally:
    for p in procs.values():
        launcher.stop(p)

os.makedirs(os.path.join(here, "results"), exist_ok=True)
with open(os.path.join(here, "results", f"{run_id}.json"), "w") as f:
    json.dump(result, f, indent=2)
print(json.dumps(result, indent=2))
print("PASS" if result["pass"] else "FAIL", "against the response measure")
