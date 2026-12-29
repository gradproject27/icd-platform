"""Weaknesses through the real API, worker and database: only a verified one that the attack uses
changes a risk, and it does so for the undecided incidents at once."""

from tests.e2e.test_company_risk import COMPANY, company, confirm, injection, risks, updates

__all__ = ["company", "confirm"]  # fixtures
SCAN = COMPANY.with_name("weaknesses.csv")


def scan(people, content, dry_run=False):
    return (
        people["risk_owner"]
        .post(
            "/vulnerabilities/import",
            params={"source": "Scan", "dry_run": dry_run},
            files={"file": ("s.csv", content)},
        )
        .json()
    )


def listed(people, **params):
    return people["soc_analyst"].get("/vulnerabilities", params=params).json()["items"]


def test_only_a_verified_weakness_changes_the_risk(people, send, company, confirm):
    company()
    confirm("web-01")
    send("web-access", "a.log", injection(), host="web-01")
    [(incident_id, before)] = risks(people).items()
    assert before["score"] == 50
    context = people["soc_analyst"].get(f"/incidents/{incident_id}/context").json()
    assert (context["weaknesses"], context["no_information"]) == ([], ["web-01"])

    owner = people["risk_owner"]
    body = {"asset_id": "web-01", "cve": "CWE-89", "title": "SQL injection in the search",
            "severity": "critical", "cvss": 9.8, "epss": 0.97, "source": "Tester"}  # fmt: skip
    made = owner.post("/vulnerabilities", json=body)
    assert made.status_code == 201, made.text
    assert (made.json()["verified_by"], made.json()["epss"]) == (None, 0.97)
    assert risks(people)[incident_id] == before, "a reported one, however serious, changes nothing"

    path = f"/vulnerabilities/{made.json()['vulnerability_id']}/verification"
    proof = {"verified": True, "evidence": "Repeated by hand", "attacks": ["web-sql-injection"]}
    assert people["soc_analyst"].put(path, json=proof).status_code == 403
    assert owner.put(path, json=proof | {"evidence": None}).status_code == 422
    assert owner.put(path, json=proof | {"attacks": ["web-scan"]}).status_code == 422
    assert owner.put(path, json=proof).json()["verified_by"] == "risk-owner"
    after = risks(people)[incident_id]
    assert (after["score"], after["nist"]["assets"][0]["weaknesses"]) == (80, ["CWE-89"])
    [line] = updates(people, incident_id)
    assert (line["change"], line["previous_risk_score"], line["risk_score"]) == (
        "CWE-89 verified", 50, 80,
    )  # fmt: skip
    context = people["soc_analyst"].get(f"/incidents/{incident_id}/context").json()
    assert context["weaknesses"][0]["verified"] and context["no_information"] == []

    assert owner.put(path, json=proof).status_code == 200
    assert len(updates(people, incident_id)) == 1, "the same again changes nothing"
    assert owner.put(path, json={"verified": False}).json()["attacks"] == []
    assert risks(people)[incident_id]["score"] == 50


def test_a_repair_counts_from_its_own_day(people, send, company, confirm):
    company()
    confirm("web-01")
    assert scan(people, SCAN.read_bytes())["created"] == 3
    send("web-access", "a.log", injection(), host="web-01")
    [(incident_id, risk)] = risks(people).items()
    assert risk["score"] == 80
    [item] = listed(people, verified=True)
    path = f"/vulnerabilities/{item['vulnerability_id']}"
    owner = people["risk_owner"]
    accepted = owner.put(path, json={"status": "accepted", "note": "Until the new release"})
    assert accepted.status_code == 200
    assert risks(people)[incident_id]["score"] == 80, "an accepted weakness is still there"
    assert owner.put(path, json={"status": "open", "fixed_on": "2026-01-01"}).status_code == 422
    assert owner.put(path, json={"status": "fixed", "fixed_on": "2999-01-01"}).status_code == 422
    today = owner.put(path, json={"status": "fixed"}).json()
    assert today["fixed_on"] and risks(people)[incident_id]["score"] == 80
    earlier = owner.put(path, json={"status": "fixed", "fixed_on": "2020-01-01"}).json()
    assert earlier["fixed_on"] == "2020-01-01" and risks(people)[incident_id]["score"] == 50


def test_what_a_scan_may_say(people, send, company, confirm):
    company()
    confirm("web-01")
    send("web-access", "a.log", injection(), host="web-01")
    [incident_id] = risks(people)
    content = SCAN.read_bytes()
    assert scan(people, content, dry_run=True)["created"] == 3 and listed(people) == []
    assert scan(people, content)["created"] == 3
    assert risks(people)[incident_id]["score"] == 80
    assert [i["cve"] for i in listed(people, verified=True)] == ["CWE-89"]
    assert scan(people, content)["unchanged"] == 3

    # A later scan without the columns keeps what a person verified.
    plain = "asset,cve,title,cvss\nweb-01,CWE-89,SQL injection,9.1\n"
    assert scan(people, plain)["updated"] == 1
    [item] = listed(people, verified=True)
    assert (item["cvss"], item["attacks"]) == (9.1, ["web-sql-injection"])

    # Repaired, and found again: a person has to look again.
    people["risk_owner"].put(f"/vulnerabilities/{item['vulnerability_id']}",
                             json={"status": "fixed"})  # fmt: skip
    assert scan(people, plain)["updated"] == 1
    assert listed(people, verified=True) == []
    assert risks(people)[incident_id]["score"] == 50

    head = "asset,cve,cvss,epss,verified,evidence,attacks\n"
    for row in ("web-01,CWE-89,9,1.5,,,", "web-01,CWE-89,9,,yes,,", "web-01,CWE-89,9,,maybe,,",
                "web-01,CWE-89,9,,yes,Seen,nothing", "web-01,ABC-1,9,,,,"):  # fmt: skip
        answer = scan(people, head + row + "\n")
        assert not answer["applied"] and len(answer["problems"]) == 1, row
