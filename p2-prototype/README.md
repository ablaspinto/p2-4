# P2.4 Prototype: New paper application (scanned image)

A thin vertical slice of Group 2's architecture: the scanned paper application path, with the OCR outage QA scenario built in.

```
Scan / Mail-in UI -> API Gateway -> Mail-in Service -> DM -> OCR -> Parser
                                          |  (durable queue + circuit breaker + outbox)
                                          v
                                    Message Bus -> Application Processing Service
                                                   (confidence score per field)
                                                   -> auto-approved / flagged for review
```

## Setup

Python 3.9+.

```
pip install flask requests pillow
python make_samples.py samples 20     # fake scanned applications (already included)
```

## Run the demo

```
python run_all.py                 # mock Forms Services, works anywhere
python run_all.py --mode real     # the RIT Forms Services on seappserver1
```

Open http://127.0.0.1:8000 and upload some files from `samples/`.

**Demo script**
1. Take OCR down: `curl -X POST http://127.0.0.1:8202/_fault/down`
2. Upload 5 to 10 samples. They all show **Waiting for extraction**, and nothing fails.
3. Optional: stop the Mail-in Service and start it again with `python mailin_service.py`. The applications are still there.
4. Bring OCR back: `curl -X POST http://127.0.0.1:8202/_fault/up`
5. Within a few seconds they move to **Auto-approved** or **Flagged for review** without being uploaded again. Flagged ones show which field had low confidence and why.
6. Show the circuit breaker history at http://127.0.0.1:8101/health

## Measure the QA scenario

```
python measure_qa.py --n 20 --outage 30 --restart-mailin   # the scenario as written
python measure_qa.py --no-outage --n 20                    # baseline
python measure_qa.py --n 80 --outage 30 --workers 2        # bigger backlog
python measure_qa.py --mode real --n 10 --outage 30        # against the RIT services
```

Results are saved as JSON in `results/`.

## Using the real RIT Forms Services

Every Forms Services call is in `forms_client.py`, and the paths are in `config.py`. Before `--mode real`, check these against your completed Services Investigation notebook:

| What | Where | Current guess |
|---|---|---|
| DM download query parameter | `DM_DOWNLOAD_PARAM` | `filename` |
| Key holding the file name in the `processfileasync` response | `_monitor_name()` in forms_client.py | tries `_fileName`, `fileName`, `filename`... |
| Parser ReadForm path and request | `PARSER_READFORM_PATH`, `parser_read_form()` | `POST /parserservice/api/readform` with the text as a file |
| Labels the real Parser returns | `FIELD_ALIASES` | Name, Email, Phone, Mailing Address, Position... |

The real DM only takes uploads over FTP (Group 2's risk list). Set `DM_FTP_HOST`, `DM_FTP_USER` and `DM_FTP_PASS` if you have access. Otherwise, use **Import from DM** in the UI, which pulls scans that are already in DM (listfiles and downloadfile), so all 3 services are still used.

The OCR outage switch (`fault_proxy.py`) sits in front of OCR in both modes, so the outage test works against the real OCR too.

## What is real and what is a stand-in

| Group 2 component | In this prototype |
|---|---|
| Scan / Mail-in UI | `static/index.html` |
| API Gateway (AWS API Gateway) | `gateway.py`, with an API key check instead of Shibboleth |
| Mail-in Service | `mailin_service.py`, built as designed |
| DM, OCR, Parser (RIT Forms Services) | Real in `--mode real`; `mock_forms.py` otherwise |
| Message Bus (Amazon SQS) | `bus.py`, a durable SQLite queue with visibility timeout and ack, like SQS |
| Application Processing Service | `processing_service.py`, built as designed (confidence scoring, approve or flag) |
| Databases per service | Separate SQLite files: `mailin.db`, `processing.db`, `message_bus.db` |
| Reviewer portal, Application Sender, ATS, email | Out of scope for this slice |

The mock OCR can't read pixels, so each sample PNG also carries its text in a PNG metadata chunk. The real OCR reads the rendered text instead.
