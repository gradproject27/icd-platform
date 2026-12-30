# Synthetic log files

Made by hand for tests, the acceptance run and the demonstration. No line comes from a real system. The outside addresses are from the documentation ranges (`203.0.113.0/24`, `198.51.100.0/24`), the hosts and accounts are invented, and the encoded PowerShell command only holds a harmless text.

| File | Upload as | What it holds |
| --- | --- | --- |
| `web-access.log` | `web-access`, source host `web-01` | Normal visitors, then one address that scans for hidden pages, tries SQL injection and path traversal, and downloads `/.env` |
| `linux-auth.log` | `linux-auth` | Normal administration, then failed sign-ins from the same address, a successful one, `/etc/shadow` read with sudo, a new account and its `sudo` rights. One line is not a log line and must be quarantined |
| `wazuh-alerts.json` | `wazuh-alerts` | Four findings as Wazuh 4 writes them, two of them at level 7 or higher |
| `windows-events.jsonl` | `windows-events` | A Windows workstation: normal use, a hidden PowerShell command, a dump of the password memory, and a cleared security log |
| `windows-kerberos.jsonl` | `windows-events` | A domain controller (`DC-01`): normal Kerberos tickets, one clock-skew failure that must not count, then one address tries six accounts with wrong passwords (4771), signs in as one of them (4624), and asks for RC4 tickets to four service accounts (4769, Kerberoasting). Addresses as Kerberos writes them (`::ffff:10.10.4.66`) |
| `fortigate.log` | `fortigate` | A FortiGate firewall (`fw-01`), FortiOS key=value: normal traffic, then one address scans 14 ports of the web server and sweeps 12 hosts on port 3389 (all denied), an IPS block of an SQL injection (high) and a scanner hit (low), and four failed admin sign-ins. The IPS signatures (`LAB.*`, IDs 9000xx) are invented |
| `suricata-eve.json` | `suricata` | A Suricata sensor (`ids-01`), EVE JSON: normal DNS, TLS and flows, then alerts for a port sweep, an SQL injection and a scanner, 11 dropped probes, and an outbound connection to a lab C2 port. The rules (`LAB ...`, IDs 9000xxx) are invented. The last line is a `stats` record and must be quarantined |
