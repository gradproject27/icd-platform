"""The fixed rules of the governance pages, without a database."""

from itertools import combinations
from random import Random

import pytest

from app.grc import pdf, planning
from app.grc.library import load_library
from tests.grc.make_pdf import make_pdf


def test_the_library_holds_together():
    library = load_library()  # it checks every reference itself
    linked = {ref for c in library.controls.values() for ref in c.clauses}
    assert {ref.split(":")[0] for ref in linked} == set(library.standards)
    assert all(c.policy and c.standard and c.procedure for c in library.controls.values())
    assert sum(m.relation == "conflicting" for m in library.mappings) == 3


def test_a_regulation_is_read_with_its_pages_and_duties():
    read = pdf.read_regulation(
        make_pdf(
            [
                ["Law on Shops", "Contents", "Article 1", "Article 2"],
                ["Article 1: Records", "The shop shall keep a record of", "every visit for a year.",
                 "The word shop means any shop."],
                ["Article 2 (Sale)", "The shop must not sell the record. It may publish totals."],
            ]
        )
    )  # fmt: skip
    assert read["pages"] == 3
    one, two = read["clauses"]
    assert (one["ref"], one["page"]) == ("Article 1", 2)
    assert one["duties"] == [
        {"kind": "must", "text": "Records The shop shall keep a record of every visit for a year."}
    ]
    assert (two["ref"], two["page"]) == ("Article 2", 3)
    assert [d["kind"] for d in two["duties"]] == ["must_not"]


def test_arabic_and_numbered_articles():
    arabic = "\u0627\u0644\u0645\u0627\u062f\u0629 \u0667"  # "Article 7" in Arabic digits
    duty = "\u064a\u0644\u062a\u0632\u0645 \u0627\u0644\u0645\u062a\u062d\u0643\u0645"
    [clause] = pdf.clauses_of([f"{arabic}\n{duty}"])
    assert clause.ref == arabic and [d.kind for d in clause.duties] == ["must"]
    # As a browser writes it into a PDF: the number first.
    [turned] = pdf.clauses_of([f"1 {arabic[:-2]}\n{duty}"])
    assert turned.ref == f"{arabic[:-2]} 1" and len(turned.duties) == 1
    [first, second] = pdf.clauses_of(["4.1 Logs\nLogs must be kept.\n4.2 Doors\nDoors are doors."])
    assert (first.ref, second.ref, len(first.duties), len(second.duties)) == ("4.1", "4.2", 1, 0)


@pytest.mark.parametrize(
    ("content", "why"),
    [
        (b"hello", "not a PDF"),
        (b"%PDF-1.4 broken", "not a readable PDF"),
        (make_pdf([[]]), "no text"),
        (make_pdf([["A letter without articles"]]), "No articles"),
        pytest.param(b"%PDF-" + b"x" * pdf.MAX_BYTES, "larger than", id="too large"),
    ],
)
def test_a_file_that_cannot_be_read_says_why(content, why):
    with pytest.raises(pdf.Unreadable, match=why):
        pdf.read_regulation(content)


def test_the_budget_plan_is_the_best_of_all_combinations():
    random = Random(1)
    for _ in range(60):
        before = {risk: random.choice([20, 50, 80, 100]) for risk in range(4)}
        options = [
            (
                random.randrange(1, 50),
                {
                    r: random.choice([p for p in (0, 20, 50, 80) if p < before[r]])
                    for r in random.sample(range(4), random.randrange(1, 4))
                },
            )
            for _ in range(8)
        ]
        budget = random.randrange(0, 200)

        def worth(chosen, options=options, before=before):
            left = dict(before)
            for i in chosen:
                for risk, points in options[i][1].items():
                    left[risk] = min(left[risk], points)
            return sum(before.values()) - sum(left.values()), -sum(options[i][0] for i in chosen)

        possible = [
            c
            for n in range(9)
            for c in combinations(range(8), n)
            if sum(options[i][0] for i in c) <= budget
        ]
        chosen = planning.best_choice(
            budget, [o[0] for o in options], [o[1] for o in options], before
        )
        assert chosen in possible
        assert worth(chosen) == max(worth(c) for c in possible)


@pytest.mark.parametrize(
    ("downtime", "point", "site"),
    [(60, 0, "mirrored"), (61, 15, "hot"), (1439, 60, "hot"), (1440, 60, "warm"),
     (4320, None, "warm"), (4321, 1440, "cold"), (10080, 15, "hot")],
)  # fmt: skip
def test_the_recovery_site_follows_the_downtime_and_the_recovery_point(downtime, point, site):
    assert planning.site_for(downtime, point)[0] == site


def test_a_vague_contract_and_a_good_one():
    vague = planning.check_contract(
        "1. Service\nThe supplier will use commercially\nreasonable efforts to keep the service "
        "up.\n2. Incidents\nIt tells the customer promptly.\nCredits are the sole remedy."
    )
    assert [(v.line, v.words) for v in vague.vague] == [
        (2, "commercially reasonable efforts"),
        (5, "promptly"),
        (6, "are the sole remedy"),
    ]
    assert len(vague.missing) == len(planning.NEEDED)
    good = planning.check_contract(
        "The service shall be up 99.9 % of each month. The recovery time is 4 hours and the "
        "recovery point is 15 minutes. The supplier shall report every security incident within "
        "24 hours. For each missed promise a penalty of 10 % is due. The customer has the right "
        "to audit once a year. A subcontractor needs written consent. All data is deleted within "
        "30 days after the end."
    )
    assert (good.vague, good.missing) == ([], [])
