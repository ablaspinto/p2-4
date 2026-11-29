"""Run the whole prototype for the demo.

  python run_all.py              # mock Forms Services (works anywhere)
  python run_all.py --mode real  # the RIT Forms Services on seappserver1

Then open http://127.0.0.1:8000 for the Scan / Mail-in UI.
Simulate the OCR outage with:  curl -X POST http://127.0.0.1:8202/_fault/down   (and /_fault/up)
"""
import argparse
import os
import shutil
import time

import launcher

ap = argparse.ArgumentParser()
ap.add_argument("--mode", choices=["mock", "real"], default="mock")
ap.add_argument("--keep-data", action="store_true", help="keep applications from the last run")
args = ap.parse_args()

data = os.path.join(launcher.HERE, "data")
if not args.keep_data:
    shutil.rmtree(data, ignore_errors=True)
env, procs = launcher.start_all(args.mode, data)
print(f"Prototype running ({args.mode} Forms Services)")
print("  Scan / Mail-in UI ..... http://127.0.0.1:8000")
print("  OCR outage switch ..... curl -X POST http://127.0.0.1:8202/_fault/down   (/_fault/up to restore)")
print("  Mail-in health ........ http://127.0.0.1:8101/health")
print("  Logs .................. data/logs/")
print("Ctrl+C to stop")
try:
    while True:
        time.sleep(1)
except KeyboardInterrupt:
    for p in procs.values():
        launcher.stop(p)
