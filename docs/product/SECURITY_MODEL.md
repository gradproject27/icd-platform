# Security model

29 December 2026. This describes what is built. The reasons and the October threat list are in [auth-and-threat-model.md](../auth-and-threat-model.md).

## Login and sessions

| Topic | Rule |
|---|---|
| Passwords | Argon2id; 12 to 128 characters. The first password must be changed before anything else can be used |
| Session | A random value in the cookie; only its hash is in the database. It ends after 30 minutes without use, or after 8 hours. Pages that refresh by themselves do not keep it alive |
| Cookie | `HttpOnly`, `SameSite=Strict`, `Secure` |
| Guessing | 5 failures for one name, or 30 from one address, in 15 minutes stop further attempts. The message is the same for every reason |
| Forged requests | Every change needs a matching `Origin` header, besides the strict cookie |
| WebSocket | The same session and permission; checked again every 5 seconds, so sign-out or a disabled account ends it |
| Changes to an account | A new role, a new password or disabling ends its sessions |
| Administrator | Cannot change their own role or disable themselves |

`ICD_AUTH_MODE=dev` switches the login off and is for development only. The default is `session`. `ICD_DEV_USER` and `ICD_DEV_ROLE` do nothing in that mode.

## Roles

| May | Security Analyst | Security Manager | Risk Owner | Auditor | Platform Administrator |
|---|---|---|---|---|---|
| Read incidents, reports, notifications | yes | yes | yes | yes | |
| Read original log lines (each view is audited) | yes | yes | | yes | |
| Decide on a response | yes | | | | |
| Close a resolved incident with a verdict, open it again, run the analysis again | yes | yes | | | |
| Own a case, write notes, record a verdict | yes | yes | | | |
| Create an incident report (real names; each one is audited) | yes | yes | | yes | |
| Read an incident's audit trail | yes | yes | | yes | yes |
| Read uploads and jobs | yes | yes | | yes | yes |
| Upload files | yes | | | | yes |
| Read assets and configuration | yes | yes | yes | yes | yes |
| Change assets | | | yes | | yes |
| Confirm the business impact of an asset | | | yes | | |
| Read and verify the whole audit trail | | | | yes | yes |
| Manage accounts | | | | | yes |

**Original log text** means the uploaded line and every field that repeats part of it: the message, the `sudo` command, the address of a web request (`extra_fields`), and the excerpt and quoted values of a rejected line. Events inside alerts and incidents come without it, for every role. A reader with this right can ask for it (`include_raw=true`); anyone else is refused, and the refusal is recorded. Each answer that holds such text writes one `raw_record.viewed` record. `tests/e2e/test_raw_log_access.py` calls every `GET` route as the Risk Owner and the Platform Administrator and looks for a marker from the raw text. The title of a Wazuh finding is the description from Wazuh's rule, not a log line, and is shown to everyone who may read alerts.

The table is `backend/app/auth/permissions.py`. A route without an entry cannot be called. `tests/auth/test_permissions.py` calls every route as every role. The browser cannot send a role: it is always read from the account.

## Safety of the response

- Every action is a simulation. A test makes sure that the executor imports nothing that can reach a network or a shell.
- An automatic step needs a target that is certain, not protected and of tier 3 or 4. Everything else goes to a person ([rule](../response-workflow-spec.md), section 7a).
- Acting on a protected, tier 1 or tier 2 asset needs a written reason.
- The dry run only reads. It starts nothing and writes nothing.

## The AI

| It cannot | Because |
|---|---|
| Invent evidence unnoticed | Each factual claim must cite events of the package that contain the names it uses. Otherwise the report is refused |
| Change a score | The score is computed before it and compared after it |
| Approve, act or gain a permission | It returns text. No module gives it a tool, an account or a path to the response engine |
| See names and addresses | Host, user and address **fields** become tokens. The full text of a `sudo` command, the name of the uploaded file and the description of a Wazuh rule are left out. A name that no field of the event holds can still stand in a summary, and event IDs of the research datasets contain the file name |

Text in a log can try to instruct the model. ICD removes markup, plants a marker and refuses a report that repeats it. This lowers the risk. It does not remove it, which is why the model has no power to act.

## Audit

- Each record contains the hash of the one before (SHA-256). A change, removal, insertion or new order is found.
- Taking a case, a note, a verdict, opening again and each report are recorded too.
- A report's SHA-256 is in the chain, so an auditor can see whether a file is exactly what ICD created. The report itself is not encrypted or signed.
- The application's database account can only add records. The database refuses `UPDATE`, `DELETE` and `TRUNCATE`.
- The **owner** of the database could rewrite everything. A **checkpoint** shows that: a position and its hash, signed with `ICD_AUDIT_KEY`. Keep the key and the checkpoints on another machine. Without them, removal of the newest records cannot be seen.

```bash
docker compose exec api python -m app.audit verify
docker compose exec -e ICD_AUDIT_KEY api python -m app.audit checkpoint --out /tmp/cp
```

## Known weaknesses

| Weakness | What to do now |
|---|---|
| No multi-factor login, no single sign-on | Keep ICD on an internal network or behind a VPN |
| Wrong passwords on purpose can lock a name for 15 minutes | Keep two administrators |
| Behind another proxy, or when used on the server itself, all users may share one address for the 30-failure limit | Watch `auth.lockout` in the audit trail |
| Uploads are stored unencrypted and are not scanned for malware. ICD never runs them | Encrypt the disk |
| Backups hold unmasked data and password hashes | Protect them like the server |
| Risk, response and evidence settings are files; a change is not approved by a second person | Restrict access to the server; review changes in Git |
| Every analyst and manager sees every incident; there are no groups | Give accounts only to people who may see all |
| The rules' trust values are judgements, not measured rates | Tune them on your own logs before relying on them |
| Records are never deleted automatically | Decide a retention period before real use |
| No outside security test, no automatic check of dependencies for known faults | Both are on the roadmap before a paid pilot |
