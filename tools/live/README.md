# Live log sender

`send_logs.py` plays lab log files into a running ICD as if they were being written right now.
Each line gets today's time stamp (the gaps between lines are kept, or shortened), and the
lines are pushed to ICD's connector for their source as their time comes, a few at a time, the
way a log shipper would send them. It needs only Python 3.11 or later and no extra packages.

Use only invented lab data: the files in `fixtures/logs`, or lines written the same way. Never
send logs from a real computer to a demonstration.

## 1. Once per stack: create the connectors

You need an account with the `system_administrator` role:

```bash
docker compose exec api python -m app.auth create-user admin --role system_administrator
# sign in once in the dashboard and set a new password
```

Then create one push connector per source (Linux sign-ins, the web server `web-01`, Windows and
AD, Wazuh, the FortiGate firewall, the Suricata IDS):

```bash
ICD_USER=admin ICD_PASSWORD='<the new password>' \
  python tools/live/send_logs.py --url http://localhost:8080 setup
```

The ids and tokens go into `.live-connectors.json`. That file is git-ignored and holds secrets,
so keep it out of commits and out of screenshots. After `docker compose down --volumes`, delete
the file and run `setup` again. Running `setup` again on the same stack only creates the
connectors that are missing (for example the two network devices, after an update).

## 2. During the demonstration: play the logs

```bash
python tools/live/send_logs.py --url http://localhost:8080 play \
  fixtures/logs/linux-auth.log fixtures/logs/web-access.log fixtures/logs/windows-events.jsonl \
  fixtures/logs/windows-kerberos.jsonl fixtures/logs/fortigate.log fixtures/logs/suricata-eve.json
```

Each file plays in its own thread, so the sources arrive together. The source comes from the
file name (`linux-auth`, `auth`, `secure`, `web-access`, `access`, `windows-events`, `windows-kerberos`,
`wazuh-alerts`, `alerts`, `fortigate`, `suricata`, `suricata-eve`, `eve`); use `--source` for any
other name. FortiGate lines get a new `date`, `time` and `eventtime` together, in the line's own
`tz`.

| Option | Default | Meaning |
|---|---|---|
| `--speed` | 60 | Time runs this many times faster (60: one hour of log takes one minute). |
| `--max-gap` | 20 | The longest wait between two lines, in seconds. |
| `--every` | 3 | Send what has come due every N seconds. |
| `--delay` | 2 | Seconds before the first line. |
| `--dry-run` | off | Print the re-stamped lines and send nothing. |

With `--speed 600 --max-gap 3`, the four sample files play in about half a minute. Alerts and
incidents show up in the dashboard while the lines are still arriving, and an incident grows
as later lines join it.

In a Codespace, use the forwarded address
(`https://<codespace>-8080.app.github.dev`) as `--url`, or run the sender inside the Codespace
with `http://localhost:8080`.

## 3. The demonstration's attacks, one at a time

`scenario` plays one named attack from `fixtures/logs` with the same options as `play`.
`scenario` alone lists them:

```bash
python tools/live/send_logs.py --url http://localhost:8080 scenario recon
```

| Name | Attack | Files | Alerts it raises |
|---|---|---|---|
| `recon` | Reconnaissance at the firewall: an outside address scans 14 ports of the web server and sweeps 12 hosts on 3389, the IPS blocks an SQL injection, four failed admin sign-ins | `fortigate.log` | `net-port-scan`, `net-host-sweep`, `fortigate:900001` |
| `web` | Attack on the public website: hidden pages, SQL injection, path traversal, `/.env` downloaded, seen by the web server and the IDS | `web-access.log`, `suricata-eve.json` | `web-scan`, `web-sql-injection`, `web-path-traversal`, `web-secret-file-read`, `net-port-scan`, `suricata:9000101`, `suricata:9000201`, `suricata:9000301` |
| `kerberos` | Password spray on the domain controller, a sign-in with one of the accounts, then Kerberoasting (RC4 tickets for four service accounts) | `windows-kerberos.jsonl` | `auth-password-spraying`, `auth-brute-force`, `auth-success-after-failures`, `windows-kerberoasting` |
| `linux` | Linux server takeover: failed SSH sign-ins, a successful one, `/etc/shadow` read with sudo, a new account with sudo rights; Wazuh too | `linux-auth.log`, `wazuh-alerts.json` | `auth-brute-force`, `auth-password-spraying`, `auth-success-after-failures`, `linux-sudo-sensitive`, `account-created`, `privileged-group-change`, `wazuh:550`, `wazuh:5712` |
| `workstation` | Credential theft on a workstation: hidden PowerShell, a dump of the password memory, the security log cleared | `windows-events.jsonl` | `windows-encoded-powershell`, `windows-lsass-access`, `windows-lsass-dump`, `windows-log-cleared` |

At the default speed each one takes between a few seconds and three and a half minutes
(`linux` is the longest). A test checks that ICD's own rules still raise exactly these alerts
from these files.

ICD joins alerts into incidents within one source. So each scenario makes its own incidents,
even though `recon`, `web` and `linux` all come from the same outside address
(`203.0.113.50`), and a scenario with two sources gives one incident per source. In a test run on
the v2 stack, playing all five one after another made seven incidents:

| Scenario | Incidents (stub model, NIST scoring) |
|---|---|
| `recon` | Active Scanning, 50 medium |
| `kerberos` | Steal or Forge Kerberos Tickets, 80 high |
| `web` | Exploit Public-Facing Application, 80 high (web server); the same, 80 high (IDS) |
| `workstation` | Indicator Removal, 80 high |
| `linux` | Abuse Elevation Control Mechanism, 80 high (Linux); Brute Force, 50 medium (Wazuh) |

`kerberos` and `workstation` are both `windows-events`. Played at the same moment, they can join
on a shared account; one after the other, they stayed apart.

## The lab check

Before anything is sent (also with `--dry-run`), the sender reads every line and stops if one
names something outside the lab. It names the file, the line and what it found, and sends
nothing.

- Addresses must be in `10.0.0.0/16` or `10.10.0.0/16` (the lab inside), or in the ranges
  reserved for documentation: `192.0.2.0/24`, `198.51.100.0/24`, `203.0.113.0/24`,
  `2001:db8::/32`. Loopback and `0.0.0.0` are allowed. Home and office networks (`192.168.x`,
  `172.16-31.x`) are not.
- Host names (the syslog host, Windows `Hostname`/`Computer`/`Workstation`, Wazuh agent and
  manager, FortiGate `devname`, Suricata `host`) must end in a domain reserved for examples
  (`.example`, `.test`, `.invalid`, `.localhost`, `example.com/net/org`) or be a short lab name
  such as `web-01`, `DC-01`, `fw-01` or `wazuh-lab`. A laptop's name such as `DESKTOP-4F2KQ9A`
  is refused.
- Lab data that uses other names: add them with `--lab-network CIDR` and `--lab-host NAME`
  (both can be repeated). There is no switch that turns the check off.

The check catches a real log sent by mistake. It cannot prove that a log was invented: a real
log could use these ranges, and user names, URLs and domains inside messages are not checked.

## If something goes wrong

- `401` on play: the stack was reset and the tokens are old. Delete `.live-connectors.json`
  and run `setup` again.
- `429`: ICD has 200 uploads waiting. The sender waits and tries again by itself.
- `Not sent: these lines name something outside the lab`: see [the lab check](#the-lab-check).
- A line with no time stamp the sender can read is sent unchanged, together with the line
  before it.
