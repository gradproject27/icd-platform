# Governance

30 December 2026. Page `/governance`. Code: `backend/app/grc/`, migration 0022. **Nothing here changes a risk score, and no AI has a part in it.** ICD certifies nothing.

## What ICD brings with it

`backend/app/grc/library.toml`, version `library-2`: 7 laws and standards (ISO/IEC 27001:2022, ISO/IEC 42001:2023, PCI DSS 4.0.1, GDPR, Egypt PDPL with Decree 816 of 2025, NIST SP 800-53 and 800-30), 88 clauses, 21 controls and 27 proposed mappings. The clauses are a selection with short titles in our own words, not the text. The ISO texts are not free; the PCI DSS numbers were not compared with the original document. **Compare every number with your own copy.**

## The parts of the page

| Part | What it does | Who |
|---|---|---|
| Standards and gaps | Each clause with its controls. The result is that of the worst control. A clause without a control is a gap. | Manager, Risk Owner link a control, with a reason |
| From clause to risk | Control, clauses, documents, evidence, attacks that got through, risks on the register | read |
| Mappings and conflicts | Two clauses side by side, with relation, reason and difference. Three pairs conflict, such as deleting personal data and keeping logs for 12 months. | A person decides, never the one who proposed it |
| New regulation | Reads a PDF into articles with page and duties | A person confirms each article before it counts |
| Policies | Policy, standard and procedure for a control, drafted from fixed texts, with their clauses | A Risk Owner who did not write it approves |
| AI models | Each model that wrote a report: owner, purpose, data, limits, protection, laws | A Risk Owner who did not describe it approves |
| Budget | The options that take away the most risk for the money | Manager, Risk Owner enter options |
| Recovery and contracts | Recovery site per asset; vague words and missing promises in a contract | read |

## Results of a control

| Result | Meaning |
|---|---|
| Holds | ICD checked its own records and found nothing wrong |
| Needs attention | ICD found something, and says what |
| An attack got through | A rule confirmed that an attack worked which this control should stop. It stays until the incident has ended and its review is approved |
| A person must check | ICD cannot see it from inside |

## Reading a PDF

An article starts at a line such as `Article 7`, `Section 2.1`, `4.2.1 Title` or the Arabic heading. A duty is a sentence with a word such as *shall* or *must*. Limits: 10 MB, 400 pages, 30 seconds, 1 GB of memory, in a process of its own. A scan has no text and is refused. The file is not kept, its text is. It was tested with small English and Arabic PDFs that we made, not with a real law.

## Budget

Up to 16 options, each with a cost and the level that a risk would have afterwards. **A person types in both; they are estimates.** ICD compares every combination and takes the one with the largest fall of points (0, 20, 50, 80, 100 for the five levels), then the lowest cost. Two options on the same risk do not add up: the lower result counts. An option changes nothing in the risk register.

## Recovery site

| Longest downtime (MTD) | Site |
|---|---|
| Up to 1 hour | Mirrored |
| Less than 1 day | Hot |
| 1 to 3 days | Warm |
| More than 3 days | Cold |

A recovery point of 15 minutes or less needs at least a hot site. These limits are our own proposal. ICD knows no prices.

## Contract check

Fixed word lists for English texts. It finds words that promise nothing, such as *reasonable efforts*, and eight things that should be there, such as the time to report an incident. A promise that ICD finds can still be bad. The text is not stored. It is no legal advice.
