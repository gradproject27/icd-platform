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

## If something goes wrong

- `401` on play: the stack was reset and the tokens are old. Delete `.live-connectors.json`
  and run `setup` again.
- `429`: ICD has 200 uploads waiting. The sender waits and tries again by itself.
- A line with no time stamp the sender can read is sent unchanged, together with the line
  before it.
