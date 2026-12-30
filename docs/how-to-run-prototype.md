# How to run the ICD prototype

| | |
|---|---|
| **Owner** | C1 (Platform and Integration) |
| **Status** | 24 Nov 2026, checked on `main` after PRs #46 to #49 |
| **What it is** | The initial prototype of the full ICD system: one `docker compose` stack that goes from an uploaded log file to a stored, analysed, risk-scored incident, a freeze with a 60-second response window, and a simulated response with a full audit trail. For an installation that people will use, follow [product/ON_PREMISE_DEPLOYMENT.md](product/ON_PREMISE_DEPLOYMENT.md) |

Every response action is **simulated**, and its record is labelled `SIMULATED`. Nothing touches a real host.

> **Since 29 Dec 2026** the main demonstration uses ordinary logs and goes to a closed case: [demo-script.md](demo-script.md), first section. The paths A and B below still work.

## 1. What you need

- Docker Desktop (Windows, WSL 2 backend) or Docker Engine with the Compose plugin (Linux).
- Git.
- Python 3.12 or later on the host, only for the helper scripts in `tools/`. `tools/c1/demo_reset.py` and `tools/c2/demo_edge_cases.py` need the standard library only; `tools/c2/make_demo_slice.py` (section 6) also needs the backend packages.
- About 3 GB of free disk for the images.

## 2. Start the stack (about 3 minutes the first time)

```powershell
git clone https://github.com/gradproject27/icd-platform.git
cd icd-platform
Copy-Item .env.example .env          # Linux/macOS: cp .env.example .env
docker compose up --build --detach --wait
docker compose ps                    # db, api, worker, worker-ai and web all "(healthy)"
docker compose exec api python -m app.auth create-user admin --role system_administrator
docker compose exec api python -m app.auth create-user analyst --role soc_analyst
```

Each `create-user` prints a first password once. Sign in with it and choose your own.

Open http://localhost:8080. The header shows **API online**. The API's own docs (http://localhost:8000/docs) exist only with `ICD_AUTH_MODE=dev`, which has no login and is for development only.

`.env.example` already holds what the demo needs: `ICD_ANALYSIS_BACKEND=stub` (no model needed). Change both database passwords before any other use.

## 3. Reset to a clean demo state

```bash
export ICD_COOKIE=$(ICD_USER=analyst ICD_PASSWORD=... python tools/c1/login.py)
python tools/c1/demo_reset.py --no-upload
```

It stops the workers, empties every app table and stored upload (the schema and the accounts stay; the asset register and the audit trail are emptied, so never run it on a real installation), and starts the workers again. Use `--no-upload` before a live demo, so the 60-second windows open only when you upload in front of the audience.

Without `--no-upload` the reset also uploads the C3 fixture and waits until every incident is analysed. Expected output with the stub model (30 Dec 2026): `13 incidents, 3 with an open response window`.

## 4. Demo path A: the analyst decides in time

1. **Upload** (`/upload`): dataset source **Synthetic fixture (JSON list of Events)**, file `fixtures/correlation/events.json`, click Upload. The steps go Uploaded, Validating, Parsing, Correlating, Done; the intake summary shows 43 records read, 43 stored, 0 quarantined.
2. **Incidents** (`/incidents`): 13 incidents. The Backdoors incident on `web-01`, `db-01` and `file-01` is **High 80** and is in **Awaiting Human Decision**.
3. **AI report** (`/incidents/<id>/report`): risk 80/100, High, confidence 93%, the grounding line ("19 of 19 factual claims supported by their cited events"), and the report sections with cited event IDs. With the stub model the report says so (`[MOCK REPORT]`, `[STUB]`).
4. **Pending decision** (`/incidents/<id>/decision`): the countdown runs from the server's deadline; recommended **S2** (isolate the host and block the source IP).
5. Within 60 seconds choose **Approve recommended action (S2)**, then **Review decision**, then **Submit decision**. The incident becomes **Resolved**, the action is simulated and succeeded.
6. **Audit** (`/incidents/<id>/audit`): `Decision recorded` by `analyst (Security Analyst)`, then `Action simulated` with trigger `analyst_decision`. After the deadline nothing else is added (the window is `decided`).

## 5. Demo path B: nobody decides, ICD escalates

1. `python tools/c1/demo_reset.py --no-upload`, then repeat steps 1 to 4 of path A.
2. Do nothing. When the countdown reaches 0 the incident becomes **Escalated** and nothing is executed: `web-01` is not in the asset register, so ICD does not know what stopping it would cost.
3. **Audit**: `Response window expired`, then `Automatic response refused, escalated` with the reason, and a notification.

An automatic action at the deadline needs a target of tier 3 or 4 that is not protected ([response-workflow-spec.md](response-workflow-spec.md), section 7a). Its impact must also be confirmed by the Risk Owner. Tier 3 and 4 mean a Moderate impact or less, and then a risk is at most Medium, so a High incident always touches a more important asset too.

The full talk track, the variations (Reject, Select another scenario, a late decision refused with 409) and the stage fallbacks are in [demo-script.md](demo-script.md). The rehearsal record with screenshots' content and audit rows is [demo-runs/2026-11-24-paths-a-b.md](demo-runs/2026-11-24-paths-a-b.md).

## 6. Optional: the real UNSW-NB15 demo slice

The demo slice is 86 lines of the official `UNSW-NB15_1.csv`. Dataset rows are never committed, so build it from the official file and check its SHA-256 against the committed manifest ([fixtures/demo/README.md](../fixtures/demo/README.md)):

```powershell
python -m venv .venv; .venv\Scripts\Activate.ps1          # Linux/macOS: source .venv/bin/activate
pip install -r backend/requirements.txt                     # make_demo_slice.py uses the parser and correlation code
python -I tools/c2/unsw_download.py UNSW-NB15_1.csv --out data/
python tools/c2/make_demo_slice.py rebuild data/UNSW-NB15_1.csv --out demo/    # prints "matches"
python tools/c1/demo_reset.py --file demo/unsw-nb15-demo-slice.csv --dataset-id unsw-nb15
python tools/c2/demo_edge_cases.py demo/unsw-nb15-demo-slice.csv               # duplicate 409, malformed rows quarantined
```

The slice gives 6 incidents: High 2, Medium 2, Low 2 (`fixtures/demo/unsw-nb15-demo-slice.json`). With the stub model none of them freezes: both High incidents get confidence 0.73, under the 0.75 threshold, so they wait for a human without a timer. That is the safety rule; a freeze on UNSW data needs a real model's confidence. Show paths A and B with the fixture (sections 4 and 5). Details: rehearsal record, section 4.

## 7. Using a real model instead of the stub

Set `ICD_ANALYSIS_BACKEND` in `.env` and restart the AI worker (`docker compose up -d worker-ai`):

| Backend | When | Variables |
|---|---|---|
| `stub` (default) | No compute; demos and CI | none |
| `openai_http` | Ollama on a laptop, or the faculty cluster's model service through its SSH tunnel ([ai1-runbook.md](ai1-runbook.md) §3) | `ICD_LLM_ENDPOINT` (from the container use `host.docker.internal`), `ICD_LLM_MODEL`, `ICD_LLM_API_KEY` if needed |
| `hpc_batch` | Slurm cluster over ssh (`tools/c1/icd_analyze.sbatch`) | `ICD_HPC_*`; built and tested against a fake cluster only, not yet run on a real HPC |
| `replay` | The demo without the cluster: the 27B model's recorded answers for the fixture and the demo slice ([ai1-demo-replay.md](ai1-demo-replay.md)); `ICD_RISK_CONFIG` empty (NIST) or `risk-v0.3.toml` | `ICD_REPLAY_FILES` (optional; default every file in `backend/app/analysis/replay_data/`) |

Real-model runs have not been made inside the app yet because no compute is available; the AI1 model runs in `docs/ai1-runs/` were made with AI1's tools.

## 8. Stop, wipe, and check

```powershell
docker compose down              # stop, keep the data
docker compose down --volumes    # stop and wipe the database and uploads
```

Tests (CI runs the same): see [README.md, Lint and tests](../README.md#lint-and-tests).

## 9. If something goes wrong

| Problem | What to do |
|---|---|
| A service is not `(healthy)` | `docker compose logs migrate api worker worker-ai`; the `migrate` service applies the migrations before the others start |
| Port 8000 or 8080 in use | Change `API_PORT` / `WEB_PORT` in `.env` |
| Decision refused with 403 | You are not signed in as a Security Analyst |
| Upload refused with 409 `duplicate_upload` | The same file was already uploaded; run the reset first |
| No countdown on the High incident | Open its audit trail: the last `Status changed` lists the failed freeze preconditions in `reasons` |
| The window expired before the audience saw it | You ran the reset without `--no-upload`; reset with `--no-upload` and upload live |
| Building the image fails at `apt-get` | The backend image installs `openssh-client` (needed only for `hpc_batch`); the build needs access to `deb.debian.org` |
