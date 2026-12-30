# Detection rules

Version `detection-v2`, 29 December 2026. How ICD finds an attack in ordinary logs. The rules are in `backend/app/detection/rules.toml`; the page **Detection rules** in the dashboard shows the same file.

## How it works

1. The parser turns each line into an event ([ingestion.md](ingestion.md)).
2. After an upload is stored, every rule reads the events of its own log formats, sorted by the time in the log. Events of the same source from other uploads, up to one time window before and after, are read as well. So an attack across two files is found, in whatever order they are uploaded.
3. A rule matches one event, or counts events of one host, address or account in a time window. A window is measured in the time of the log, not the time of the upload.
4. Matches close together become one **alert** with its events, the rule version and a fingerprint of the rule file.
   A line "message repeated 20 times: [ ... ]", which rsyslog writes for equal messages, counts as 20. The alert shows this number; its list shows the stored lines.
5. The matching events are marked as suspicious. Correlation builds incidents from suspicious events only.

A rule never reads the label of a dataset. The labelled research datasets are not judged by rules, so measuring correlation on them stays fair.

## Findings of other tools

A Wazuh alert is already a judgement. From level 7 it raises an alert in ICD that says "found by the source tool": level 7 is medium, 12 high, 15 critical. Lower levels are stored as normal events.

The same holds for the network devices. A FortiGate IPS, anomaly or antivirus log raises an alert from severity medium (medium, high and critical as they are). A Suricata alert raises one from severity 2: Suricata's severity 1 is high, 2 medium; severity 3 stays an event. Their levels are in `[source_findings]` of `backend/app/detection/rules.toml`.

## The rules

| Rule | Fires when | Logs | Severity | Confidence | ATT&CK | Often wrong when |
|---|---|---|---|---|---|---|
| `auth-brute-force` | At least 5 failed sign-ins on one host from one address within 10 minutes. | Linux, Windows | medium | 0.8 | T1110 | A service or script with an old password; a user who forgot theirs. |
| `auth-password-spraying` | Failed sign-ins for at least 5 different accounts from one address within 10 minutes. On Windows the forms of one account (`CORP\alice`, `alice@corp`, `ALICE`) count once, and Kerberos pre-authentication failures (4771, wrong password or unknown account) count as failed sign-ins. | Linux, Windows | medium | 0.8 | T1110 | A gateway or proxy that many people share. |
| `auth-success-after-failures` | A sign-in succeeded from an address that failed at least 5 times on the same host in the 30 minutes before. | Linux, Windows | high | 0.8 | T1078 | A person who mistyped the password several times and then succeeded. |
| `linux-sudo-sensitive` | sudo ran a command that reads password hashes, opens a remote shell, sets the setuid bit, or downloads and runs a script. | Linux | high | 0.7 | T1548 | Planned administration, for example a password audit. |
| `linux-sudo-denied` | An account that may not use sudo tried to, or gave wrong passwords to sudo. | Linux | medium | 0.6 | T1548 | A new administrator who does not have the right yet. |
| `account-created` | A new account was created on a host. | Linux, Windows | medium | 0.6 | T1136 | Normal account management; packages that create a service account. |
| `privileged-group-change` | An account was added to sudo, wheel, admin, root, Administrators or Domain Admins. | Linux, Windows | high | 0.7 | T1098 | An approved change of rights. |
| `web-scan` | One address asked for at least 15 different paths that failed (4xx) within 5 minutes. | web | low | 0.8 | T1595 | A broken site with many dead links; your own vulnerability scanner. |
| `web-sql-injection` | The address of a request holds typical SQL injection text. | web | medium | 0.8 | T1190 | A search for text that looks like SQL; a manual page such as sleep(3); a planned test. |
| `web-path-traversal` | The address of a request tries to leave the web folder or names a system file. | web | medium | 0.8 | T1190 | Rare: badly written links with many parent folders. |
| `web-command-injection` | The address of a request holds a shell command, or a known remote code execution pattern. | web | high | 0.8 | T1190 | A list separated by \| that ends in the word id; a page that legitimately takes such text. |
| `web-secret-file-read` | The server answered with success to a request for a file that should never be public. | web | high | 0.8 | T1190 | A server that answers every address with the same page (status 200). |
| `windows-lsass-dump` | A command line writes the memory of LSASS to a file. | Windows | critical | 0.9 | T1003 | A planned memory dump by support staff. |
| `windows-lsass-access` | A process opened LSASS with rights that allow reading its memory. | Windows | high | 0.6 | T1003 | Antivirus and monitoring agents. |
| `windows-log-cleared` | Someone erased the Windows security log. | Windows | high | 0.9 | T1070 | Rare: an administrator who clears logs by hand. |
| `windows-encoded-powershell` | PowerShell was started with an encoded command. | Windows | medium | 0.6 | T1059 | Management tools that encode their commands. |
| `windows-kerberoasting` | Successful service tickets (4769) with RC4 encryption for at least 3 different service accounts, for one account from one address within 10 minutes. Not `krbtgt`, not computer accounts (`...$`). | Windows | high | 0.7 | T1558 | Old systems or applications that still use RC4; one admin tool that lists many services. |
| `windows-suspicious-service` | A new Windows service starts a shell, PowerShell or a program from a temporary or administrative folder. | Windows | high | 0.7 | T1543 | Some installers. |
| `net-port-scan` | Blocked connections from one address to at least 10 different ports within 5 minutes. | FortiGate, Suricata | medium | 0.8 | T1595 | An approved vulnerability scanner; a monitoring system that checks many services. |
| `net-host-sweep` | Blocked connections from one address to at least 10 different hosts within 5 minutes. | FortiGate, Suricata | medium | 0.75 | T1595 | Network discovery by IT staff; a misconfigured device that tries many addresses. |

The Windows rules also read the OTRF research files, which are Windows events.

## What the numbers mean

- **Severity** is how bad it is when the alert is right. The rule decides it: a field `severity` in an uploaded log cannot change it. It goes into the risk formula ([correlation-and-risk-design.md](correlation-and-risk-design.md)).
- **Confidence** is how often we expect the alert to be right. It is an engineering judgement. **It was not measured**, because no labelled logs of a normal company are available to us.
- Neither one is the business risk, and neither one says how good the AI report is.

## Limits

- Rules read the whole address and the whole command, up to 64 KiB. Filler in front of an attack does not hide it. A longer line is set aside as `line_too_long` and is not judged.
- The web patterns are tested with 42 attacks and 23 harmless addresses that we wrote ourselves (`backend/tests/detection/test_rules.py`). That is not an error rate. `|id` at the end of an address still fires, because it is also a common attack.
- When the failures are uploaded after the sign-in that they make suspicious, the alert is raised and belongs to the incident of the failures. The sign-in joins that incident as context, not as a suspicious event: ICD never changes a stored event.
- 17 rules find 17 patterns. ICD does not replace a SIEM or an EDR, and an empty alert list does not mean that nothing happened.
- Web rules see the address and the status of a request. An access log does not hold the body, so an attack in a form is not seen.
- Thresholds are fixed. A slow attack below 5 failures in 10 minutes is missed.
- The full command of `sudo` can be seen by analysts, but is not sent to the AI. The AI gets the number, technique and severity of a Wazuh finding, not its description.

## Change or add a rule

1. Edit `rules.toml`. Give a new rule `version = 1`; raise the version of a changed rule. Change `config_version`.
2. A new technique also needs its name in `[techniques]`, a stage in `correlation.toml` and a tactic in `tactics.toml`.
3. Add a case that fires and a case that stays silent in `backend/tests/detection/test_rules.py`. A test fails when a rule has none.
4. Run `pytest tests/detection tests/e2e`, then build again.

A broken rule file is refused at the start, with the reason. Old alerts keep the version that raised them.
