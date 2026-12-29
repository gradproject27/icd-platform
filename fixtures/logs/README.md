# Synthetic log files

Made by hand for tests, the acceptance run and the demonstration. No line comes from a real system. The outside addresses are from the documentation ranges (`203.0.113.0/24`, `198.51.100.0/24`), the hosts and accounts are invented, and the encoded PowerShell command only holds a harmless text.

| File | Upload as | What it holds |
| --- | --- | --- |
| `web-access.log` | `web-access`, source host `web-01` | Normal visitors, then one address that scans for hidden pages, tries SQL injection and path traversal, and downloads `/.env` |
| `linux-auth.log` | `linux-auth` | Normal administration, then failed sign-ins from the same address, a successful one, `/etc/shadow` read with sudo, a new account and its `sudo` rights. One line is not a log line and must be quarantined |
| `wazuh-alerts.json` | `wazuh-alerts` | Four findings as Wazuh 4 writes them, two of them at level 7 or higher |
| `windows-events.jsonl` | `windows-events` | A Windows workstation: normal use, a hidden PowerShell command, a dump of the password memory, and a cleared security log |
