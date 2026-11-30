# P2.4 Prototype: New Paper Application (Scanned Image)

A thin vertical slice of Group 2's architecture: the scanned paper application path, with the OCR outage QA scenario built in.

![System diagram of the prototype](docs/system-diagram.png)

## Where Things Live

Each step maps to these files:

1. A Scan Operator uploads a scanned application to the Scan/Mail-in UI: `static/index.html`
2. The API Gateway sends it to the Mail-in Service: `api_gateway.py`
3. The Mail-in Service stores it in DM Service, sends it to the OCR Service, then sends the text to the Parsing Service
	- `mailin_service.py`: The Mail-in Service's HTTP routes and startup
	- `mailin/accept_scan.py`: Turns an uploaded scan (or one imported from DM) into an application in the Waiting Queue
	- `mailin/extraction_worker.py`: Takes each application from the Waiting Queue through DM, OCR, and the Parsing Service
	- `forms_services/dm_service.py`, `forms_services/ocr_service.py`, `forms_services/parsing_service.py`: Every call to that Forms Service
	- `forms_services/call_forms_service.py`: The HTTP call and errors that all three Forms Services share
4. The Mail-in Service publishes the application to the Message Bus
	- `mailin/outbox.py`: Saves the extracted application and its event together, then relays the event to the Message Bus
	- `message_bus.py`: The Message Bus
5. The Application Processing Service gives each field a confidence score
	- `application_processing_service.py`: The Application Processing Service's HTTP routes, Message Bus subscription, and startup
	- `application_processing/map_to_standard_fields.py`: Maps parsed fields to standard fields
	- `application_processing/score_standard_fields.py`: Gives each standard field a confidence score
6. The application is either auto-approved or flagged for an Application Reviewer: `application_processing/approve_or_flag_application.py`

The OCR outage handling lives in the Mail-in Service:

- `mailin/circuit_breaker.py`: Checks whether OCR (or DM or the Parsing Service) is up before calling it. After a few failures in a row the Mail-in Service stops calling that service and lets one probe call through every few seconds until it answers again.
- `mailin/waiting_queue.py`: The Waiting Queue. An application is saved to disk with status `waiting_for_extraction` before the Scan Operator gets a response, so nothing is lost if a Forms Service or the Mail-in Service goes down. Applications that were mid-extraction when the Mail-in Service stopped go back to the Waiting Queue when it starts.
- `mailin/outbox.py`: The extracted status and the event are saved in one transaction, so a crash can't leave an application extracted but never published.

## Setup

Python 3.9+.

```
pip install flask requests pillow
python make_samples.py samples 20     # fake scans (already included)
```

## Run the Demo

```
python run_all.py                 # Mock Forms Services, works anywhere
python run_all.py --mode real     # the RIT Forms Services on seappserver1
```

Open http://127.0.0.1:8000 and upload some scans from `samples/`.

Demo script:

1. Take OCR down: `curl --request POST http://127.0.0.1:8202/_fault/down`
2. Upload 5 to 10 scans. They all show "Waiting for extraction", and nothing fails.
3. Optional: stop the Mail-in Service and start it again with `python mailin_service.py`. The applications are still there.
4. Bring OCR back: `curl --request POST http://127.0.0.1:8202/_fault/up`
5. Within a few seconds they move to "Auto-approved" or "Flagged for review" without being uploaded again. Flagged ones show which standard field had a low confidence score and why.
6. Show the circuit breaker history at http://127.0.0.1:8101/health

## Measure the QA Scenario

```
python measure_qa.py --n 20 --outage 30 --restart-mailin   # the scenario as written
python measure_qa.py --no-outage --n 20                    # baseline run
python measure_qa.py --n 80 --outage 30 --workers 2        # bigger Waiting Queue
python measure_qa.py --mode real --n 10 --outage 30        # against the RIT services
```

Results are saved as JSON in `results/`.

## Using the Real RIT Forms Services

Every Forms Services call is in `forms_services/`, and the paths are in `config.py`. Before `--mode real`, check these against your completed Services Investigation notebook:

- DM download query parameter: `DM_DOWNLOAD_FILE_NAME_PARAMETER` in `config.py`, currently `filename`
- Key holding the OCR output file name in the `processfileasync` response: `OUTPUT_FILE_NAME_KEYS` in `forms_services/ocr_service.py`, which tries `_fileName`, `fileName`, `filename`, and more
- Parsing Service ReadForm path and request: `PARSING_SERVICE_READ_FORM_PATH` in `config.py` and `read_parsed_fields_of_ocr_text()` in `forms_services/parsing_service.py`, currently `POST /parserservice/api/readform` with the OCR text as a file
- Parsed field names the real Parsing Service returns: `STANDARD_FIELD_TO_PARSED_FIELD_NAMES` in `config.py`, currently Name, Email, Phone, Mailing Address, Position, and more

The real DM only takes uploads over FTP (Group 2's risk list). Set `DM_FTP_HOST`, `DM_FTP_USER` and `DM_FTP_PASS` if you have access. Otherwise, use "Import from DM" in the UI, which pulls scans that are already in DM (listfiles and downloadfile), so all 3 Forms Services are still used.

The OCR outage switch sits in front of OCR in both modes, so the outage test works against the real OCR too.

## What Is Real and What Is a Stand-In

- Scan/Mail-in UI: `static/index.html`
- API Gateway (AWS API Gateway): `api_gateway.py`, a stand-in with an API key check instead of Shibboleth
- Mail-in Service: `mailin_service.py` and `mailin/`, built as designed
- DM, OCR, Parsing Service (RIT Forms Services): Real in `--mode real`, Mock Forms Services otherwise
- Message Bus (Amazon SQS): `message_bus.py`, a stand-in durable SQLite queue with visibility timeout and acknowledgement, like SQS
- Application Processing Service: `application_processing_service.py` and `application_processing/`, built as designed (confidence scoring, approve or flag)
- Databases per service: Separate SQLite files `mailin.db`, `processing.db`, and `message_bus.db`
- Reviewer portal, Application Sender, ATS, email: Out of scope for this slice

The mock OCR can't read pixels, so each sample scan also carries its OCR text in a PNG metadata chunk named `ocr_text`, and the mock OCR returns it after `MOCK_OCR_DELAY` seconds like the real async API. The real OCR reads the rendered text instead.
