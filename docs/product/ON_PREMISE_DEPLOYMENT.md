# On-premise installation and operation

29 December 2026. Tested with Docker Compose on one Linux machine. Checks marked **not tested** are listed at the end.

## What you need

- A Linux server with Docker Engine and the Compose plugin, and Git.
- A TLS certificate and key for the server's name.
- Optional: a model server with an OpenAI-compatible address, for example Ollama. Without one ICD runs with a stand-in (`stub`) whose reports are only placeholders.

**Size.** These are measurements, not promises:

| Measured | Result |
|---|---|
| Memory in use, idle, all containers | about 280 MB, without a model |
| Images | 276 MB (backend, shared by four services) and 74 MB (web), besides PostgreSQL |
| Parsing one 700,001-line file | peak 188 MB in the worker, about 2.4 KB of database per event (November) |
| 10,000 incidents and 200,000 events | incident list 26 ms; other pages in [TESTING_AND_EVALUATION.md](TESTING_AND_EVALUATION.md) |

A starting point that has **not** been tested under a real load: 4 CPU cores, 8 GB of memory and 50 GB of disk. The containers may use at most 10.3 GB together with the default limits (`DB_MEMORY`, `API_MEMORY`, `WORKER_MEMORY`, `WORKER_AI_MEMORY`, `WEB_MEMORY` in `.env`), so lower them on a machine with 8 GB. The model needs its own hardware.

## Install

```bash
git clone https://github.com/gradproject27/icd-platform.git && cd icd-platform
cp .env.example .env && chmod 600 .env
```

In `.env`:

1. Set `POSTGRES_PASSWORD` and `ICD_APP_DB_PASSWORD` to two different long values, letters and digits only (`openssl rand -hex 24`).
2. Leave `ICD_AUTH_MODE=session` and `ICD_COOKIE_SECURE=1`.
3. Set `ICD_TLS_DIR` to a folder with `tls.crt` (the whole chain) and `tls.key`.
4. For a real model, set `ICD_ANALYSIS_BACKEND=openai_http`, `ICD_LLM_ENDPOINT` and `ICD_LLM_MODEL`. When the model runs on the same Linux server, use the server's own network address: `localhost` is the container itself, and `host.docker.internal` exists only with Docker Desktop.

```bash
export COMPOSE_FILE=docker-compose.yml:docker-compose.tls.yml   # put it in .env to keep it
docker compose up --build --detach --wait
docker compose exec api python -m app.auth create-user admin --role system_administrator
```

The last command prints a first password once. Then, in this order:

1. Sign in, choose your own password, and create the other accounts and a second administrator.
2. **Import the asset register before the first upload** ([format](../asset-register.md)). The risk owner confirms the tiers.
3. Set `protected_networks` in `backend/app/response/response.toml` if whole networks must never be touched, change `config_version` in the same file, and build again.
4. Upload a small file and follow it to a closed incident ([user guide](../user-guide.md)). On a **test** installation, `python3 tools/acceptance/run_acceptance.py` does the whole way by itself; it adds accounts, an asset and incidents, so do not run it on a real one.

The plain `docker-compose.yml` alone listens only on the server itself (`127.0.0.1:8080`).

## What leaves the network

| Service | Can reach outside | Why |
|---|---|---|
| `db`, `worker` | no | internal network only |
| `worker-ai` | yes | the model address you set. It sends masked events. |
| `api`, `web` | technically yes | they publish a port; ICD makes no outgoing calls from them |

ICD sends no usage data. Building the images downloads packages. To be strict, allow only the model address for the server in your firewall.

## Backup and restore

```bash
export ICD_AUDIT_KEY=...            # 32 characters or more, kept off this server
tools/ops/backup.sh /srv/icd-backups
ICD_CONFIRM_RESTORE=yes tools/ops/restore.sh /srv/icd-backups/icd-<time>
```

A backup holds the database, the uploaded files, a signed audit checkpoint, the version and checksums. Run it every night with cron, copy it to another machine, and **practise the restore**. ICD may go on working meanwhile: the checkpoint is taken before the database, so it never names a record that the backup does not hold. The restore replaces the current data and ends with a check of the audit trail. In our test with a small database it took 20 seconds.

## Upgrade

```bash
tools/ops/backup.sh /srv/icd-backups
git fetch && git checkout <version>
docker compose up --build --detach --wait
```

The `migrate` service updates the database. Version `0015` adds alerts and cases; existing incidents keep their data, start without an owner, and get no alerts afterwards. Version `0016` adds two empty columns to incidents; old incidents stay separate, and new events can join one that is still open. Version `0017` adds 14 tables for the console (views, indicators, playbooks, tasks, shifts, vulnerabilities, connectors, copilot questions) and four starter playbooks; it changes no existing row. To go back, check out the version in the backup's `version.txt` and restore that backup. Do not use downgrade migrations on real data.

## Look after it

```bash
docker compose ps                                   # every service healthy
docker compose logs --since 1h api worker worker-ai # 5 files of 10 MB are kept per service
docker compose exec api python -m app.audit verify  # exit code 1 = the trail was changed
docker system df -v                                 # size of the volumes
```

There is no built-in alarm. Let your monitoring call `https://<server>/api/health` and run the audit check every day.

## Problems

| You see | Do this |
|---|---|
| `set ICD_APP_DB_PASSWORD in .env` | The value is missing in `.env` |
| `migrate` ended with an error | `docker compose logs migrate`. The API does not start on an unfinished database |
| Sign-in works, then you are signed out at once | The page is on plain HTTP. Use HTTPS, or open it on the server as `localhost` |
| 403 on every change | A proxy in front changes the host name. Set `ICD_ALLOWED_ORIGINS=https://<name>` |
| "Too many attempts" | Wait 15 minutes, or `docker compose exec api python -m app.auth reset-password NAME` |
| All analyses fail and incidents are escalated | `docker compose logs worker-ai`; test the model address. Then "Run analysis again" on the incident |
| An upload stays `queued` | `docker compose ps worker` |
| The browser goes to the wrong port | The HTTP redirect assumes port 443. Open the full HTTPS address |

## Not tested

A server without any internet access; Windows Server; many people at the same time; the memory limits under load; a volume that is full; an upgrade from a version with real data (the migration of existing audit records is tested with test data).
