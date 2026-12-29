"""Every detection rule: one case that must raise an alert and cases that must stay silent."""

from datetime import UTC, datetime, timedelta
from itertools import permutations

import pytest
from pydantic import ValidationError

from app.contracts import Detection, Event, EventLabel, LabelStatus, Provenance, Severity
from app.detection.engine import Detector, detections_by_event
from app.detection.rules import RULES_PATH, active_rules, load_rules

T0 = datetime(2026, 12, 28, 9, 0, tzinfo=UTC)
RULES = active_rules()
BY_ID = {r.id: r for r in RULES.rules}
LINUX, WEB, WINDOWS = "linux-auth", "web-access", "windows-events"


def ev(number, event_type, *, at=0.0, source=LINUX, host="web-01", ip=None, user=None, **extra):
    """at: minutes after T0."""
    return Event(
        event_id=f"e{number:03}",
        timestamp=T0 + timedelta(minutes=at),
        ingested_at=T0 + timedelta(days=1),
        event_type=event_type,
        host=host,
        src_ip=ip,
        user=user,
        label=EventLabel(status=LabelStatus.UNLABELLED),
        summary="A test event",
        provenance=Provenance(
            dataset_id=source, source_file="x.log", record_ref=f"x.log:{number}", source_format="t"
        ),
        extra_fields=extra,
    )


def findings(events, source=LINUX):
    detector = Detector(RULES, source)
    for event in events:
        detector.add(event)
    return detector.findings()


def fired(events, source=LINUX):
    return {f.detection.rule_id for f in findings(events, source)}


def failures(count, *, gap=1.0, start=0, ip="203.0.113.50", users=("root",), host="web-01"):
    return [
        ev(start + n, "logon_failure", at=(start + n) * gap, ip=ip, host=host,
           user=users[n % len(users)])
        for n in range(count)
    ]  # fmt: skip


def sudo(command, **extra):
    return [ev(1, "privileged_command", user="deploy", command=command, **extra)]


def web(url, status=200, number=1, at=0.0):
    return ev(number, "http_request", at=at, source=WEB, ip="203.0.113.50", status=status,
              url_decoded=url, path=url.split("?")[0])  # fmt: skip


def win(event_type, **extra):
    return [ev(1, event_type, source=WINDOWS, **extra)]


FIVE = ("root", "admin", "test", "oracle", "git")
# rule -> (source, events that must raise it, events that must not)
CASES = {
    "auth-brute-force": (
        LINUX,
        failures(5),
        [
            failures(4),
            failures(5, gap=3),  # 12 minutes from the first to the last
            failures(3) + failures(2, start=3, ip="203.0.113.51"),  # two addresses
            failures(3) + failures(2, start=3, host="web-02"),
            failures(5, ip=None),  # nothing to hold the group together
            [ev(n, "logon_success", at=n, ip="203.0.113.50") for n in range(5)],
        ],
    ),
    "auth-password-spraying": (
        LINUX,
        failures(5, users=FIVE),
        [failures(9, users=FIVE[:4]), failures(5, users=FIVE, gap=3)],
    ),
    "auth-success-after-failures": (
        LINUX,
        [*failures(5), ev(9, "logon_success", at=30, ip="203.0.113.50", user="root")],
        [
            [*failures(4), ev(9, "logon_success", at=5, ip="203.0.113.50")],
            [*failures(5), ev(9, "logon_success", at=5, ip="203.0.113.51")],
            [*failures(5), ev(9, "logon_success", at=31, ip="203.0.113.50")],  # only 4 in 30 min
            [ev(9, "logon_success", at=-1, ip="203.0.113.50"), *failures(5)],  # success first
        ],
    ),
    "linux-sudo-sensitive": (
        LINUX,
        sudo("/usr/bin/cat /etc/shadow"),
        [
            sudo("/usr/bin/systemctl restart nginx"),
            sudo("/usr/bin/chmod 0644 /etc/motd"),
            sudo("/usr/bin/curl -o /tmp/a https://example.org/a"),
            sudo("/usr/bin/nc -z db-01 5432"),
        ],
    ),
    "linux-sudo-denied": (
        LINUX,
        sudo("/bin/ls", action="failed"),
        [sudo("/bin/ls", action="success")],
    ),
    "account-created": (
        LINUX,
        [ev(1, "account_created", user="backup2")],
        [[ev(1, "account_change", user="backup2")]],
    ),
    "privileged-group-change": (
        LINUX,
        [ev(1, "account_change", user="backup2", group="sudo")],
        [
            [ev(1, "account_change", user="backup2", group="printers")],
            [ev(1, "account_change", user="backup2")],  # a password change
        ],
    ),
    "web-scan": (
        WEB,
        [web(f"/{n}", 404, n, n / 10) for n in range(15)],
        [
            [web(f"/{n}", 404, n, n / 10) for n in range(14)],
            [web("/same", 404, n, n / 10) for n in range(40)],  # one dead link
            [web(f"/{n}", 200, n, n / 10) for n in range(40)],  # a fast reader
            [web(f"/{n}", 404, n, n) for n in range(40)],  # one a minute
        ],
    ),
    "web-sql-injection": (
        WEB,
        [web("/p?id=1' UNION ALL SELECT password FROM users")],
        [
            [web("/search?q=select a union representative")],
            [web("/search?q=it's a trap")],
            [web("/p?sort=price;asc")],
        ],
    ),
    "web-path-traversal": (
        WEB,
        [web("/img?f=../../../../etc/hosts", 403)],
        [[web("/a/../b")], [web("/docs/etc/password-policy")]],
    ),
    "web-command-injection": (
        WEB,
        [web("/ping?h=1.1.1.1;cat /tmp/x", 500)],
        [[web("/shop?q=cat; food")], [web("/a|b")], [web("/run?cmd=status")]],
    ),
    "web-secret-file-read": (
        WEB,
        [web("/.env")],
        [[web("/.env", 404)], [web("/.env", 301)], [web("/docs/environment")]],
    ),
    "windows-lsass-dump": (
        WINDOWS,
        win("process_creation",
            CommandLine=r"rundll32.exe C:\Windows\comsvcs.dll, MiniDump 624 C:\x.dmp full"),
        [
            win("process_creation", CommandLine="procdump.exe -ma notepad.exe"),
            win("process_creation", CommandLine="rundll32.exe shell32.dll,Control_RunDLL"),
        ],
    ),
    "windows-lsass-access": (
        WINDOWS,
        win("process_access", TargetImage=r"C:\Windows\system32\lsass.exe",
            GrantedAccess="0x1010"),
        [
            win("process_access", TargetImage=r"C:\Windows\system32\lsass.exe",
                GrantedAccess="0x1000"),
            win("process_access", TargetImage=r"C:\Windows\explorer.exe", GrantedAccess="0x1010"),
        ],
    ),
    "windows-log-cleared": (
        WINDOWS,
        win("audit_log_cleared"),
        [win("process_creation", CommandLine="notepad.exe")],
    ),
    "windows-encoded-powershell": (
        WINDOWS,
        win("process_creation", CommandLine="powershell.exe -nop -enc " + "SQBFAFgA" * 5),
        [
            win("process_creation", CommandLine="powershell.exe -ExecutionPolicy Bypass -File a"),
            win("process_creation", CommandLine="powershell.exe -Encoding utf8"),
        ],
    ),
    "windows-suspicious-service": (
        WINDOWS,
        win("service_installation", ImagePath=r"%COMSPEC% /c echo x > \\.\pipe\x"),
        [win("service_installation", ImagePath=r"C:\Program Files\Backup\agent.exe")],
    ),
}  # fmt: skip


def test_every_rule_has_a_case():
    assert set(CASES) == set(BY_ID)


@pytest.mark.parametrize("rule_id", CASES)
def test_the_rule_fires(rule_id):
    source, attack, _ = CASES[rule_id]
    found = [f for f in findings(attack, source) if f.detection.rule_id == rule_id]
    assert len(found) == 1, "one attack, one alert"
    rule = BY_ID[rule_id]
    assert found[0].detection == RULES.detection(rule)
    assert dict(found[0].group).keys() == set(rule.group_by)


@pytest.mark.parametrize(
    ("rule_id", "events"), [(r, quiet) for r, (_, _, all_) in CASES.items() for quiet in all_]
)
def test_the_rule_stays_silent(rule_id, events):
    assert rule_id not in fired(events, CASES[rule_id][0])


# ---- the engine --------------------------------------------------------------------------------


def test_the_window_edge_is_inside():
    assert fired(failures(5, gap=2.5)) == {"auth-brute-force"}  # exactly 10 minutes
    assert fired(failures(5, gap=2.51)) == set()


def test_the_order_of_the_lines_changes_nothing():
    events = [*failures(5), ev(9, "logon_success", at=9, ip="203.0.113.50", user="root")]
    expected = findings(events)
    assert all(findings(order) == expected for order in list(permutations(events))[::37])


def test_a_long_attack_is_one_alert_and_a_later_one_is_another():
    hour = failures(120, gap=0.5)
    later = failures(5, start=1000)
    found = findings([*hour, *later])
    assert [len(f.hits) for f in found] == [120, 5]
    assert len({f.alert_id("upl-1") for f in found}) == 2
    assert found[0].alert_id("upl-1") == findings(hour)[0].alert_id("upl-1")
    assert found[0].alert_id("upl-1") != found[0].alert_id("upl-2")


def test_only_the_matching_events_become_suspicious():
    events = [*failures(5, gap=5), ev(9, "logon_success", at=21, ip="203.0.113.50", user="root")]
    found = findings(events)
    assert [f.detection.rule_id for f in found] == ["auth-success-after-failures"]
    assert [h.event_id for h in found[0].before] == [f"e{n:03}" for n in range(5)]
    assert set(detections_by_event(found)) == {"e009"}


def test_normal_failures_far_from_the_attack_are_not_part_of_it():
    found = findings([*failures(5), *failures(1, start=300)])
    assert [len(f.hits) for f in found] == [5]


def test_a_dataset_label_is_never_read():
    label = EventLabel(status=LabelStatus.FLAGGED, attack_type="DoS", raw_value="DoS")
    events = [e.model_copy(update={"label": label}) for e in failures(4)]
    assert fired(events) == set()


@pytest.mark.parametrize("source", ["unsw-nb15", "nf-unsw-nb15-v3", "precinct6", "fixture"])
def test_labelled_evaluation_data_is_not_judged(source):
    assert RULES.for_source(source) == []


def test_repeated_findings_of_a_source_tool_are_one_alert():
    detection = Detection(
        rule_id="wazuh:5712", rule_version="source", source="source_tool", title="Brute force",
        severity=Severity.MEDIUM, confidence=0.7, attack_type=None, technique_id=None,
    )  # fmt: skip
    events = [
        ev(n, "security_finding", at=at, ip="203.0.113.50").model_copy(
            update={"detections": [detection]}
        )
        for n, at in enumerate((0, 10, 20, 60))
    ]
    found = findings(events, "wazuh-alerts")
    assert [len(f.hits) for f in found] == [3, 1]
    assert detections_by_event(found) == {}, "the finding is on the event already"


# ---- the rule file -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("old", "new"),
    [
        ('technique = "T1110"', 'technique = "T9999"'),
        ('id = "auth-password-spraying"', 'id = "auth-brute-force"'),
        ('group_by = ["host", "src_ip"]', 'group_by = ["hots"]'),
        ("confidence = 0.8", "confidence = 1.8"),
        ('op = "is"', 'op = "like"'),
        ('distinct = "user"', 'distnct = "user"'),
    ],
)
def test_a_broken_rule_file_is_refused(tmp_path, old, new):
    text = RULES_PATH.read_text(encoding="utf-8")
    assert old in text
    path = tmp_path / "rules.toml"
    path.write_text(text.replace(old, new, 1), encoding="utf-8")
    with pytest.raises(ValidationError):
        load_rules(path)


def test_the_hash_names_the_exact_rules(tmp_path):
    path = tmp_path / "rules.toml"
    path.write_bytes(RULES_PATH.read_bytes().replace(b"\n", b"\r\n"))
    assert load_rules(path).sha256 == RULES.sha256  # a Windows checkout is the same file
    path.write_bytes(RULES_PATH.read_bytes() + b"# changed\n")
    assert load_rules(path).sha256 != RULES.sha256
