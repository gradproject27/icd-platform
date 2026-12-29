# Design of the AI investigation

29 December 2026. Design for milestone P3. **Not built.** Today ICD asks a model once over at most 50 events and checks the answer (`backend/app/analysis/service.py`). That path stays as the fallback.

## What it must do

An analyst opens an incident and sees what was looked at, what it showed, what is still unknown, and what to do next, with a line of evidence for each statement.

**It never does:** set or change a risk, approve or start an action, run SQL or a command, call a network address, change a record, or show a statement without evidence.

## One investigator, not several

One loop with good tools. A second agent is added only if a fixed set of incidents shows a clear gain.

```mermaid
stateDiagram-v2
  [*] --> queued
  queued --> collecting: fixed first steps, no model
  collecting --> asking: model asks for tools
  asking --> asking: result, next question
  asking --> concluding: enough, or limit reached
  concluding --> checking: citations, form, injection
  checking --> done
  checking --> concluding: one more try
  checking --> needs_person: refused twice
  asking --> needs_person: model fails or budget is used up
  queued --> cancelled
  asking --> cancelled: a person stops it
```

**The first steps are fixed.** Timeline, assets, related alerts and entity history are read without a model. So even without a model the workspace is useful, and the model starts with the same facts each time.

## Tools

Each tool has a name, a version, typed input, typed output, a row limit and a time limit. All of them only read.

| Tool | Input | Gives | Uses |
|---|---|---|---|
| `incident_timeline` | from, to | Events in order | `incidents/store.py` |
| `event_details` | event ids of this incident | Fields, masked | `evidence/` |
| `related_alerts` | entity, hours | Alerts with rule and technique | `api/alerts.py` logic |
| `entity_activity` | entity, hours | Counts per hour, first and last seen | `search` (P1) |
| `sign_ins` | account or host, hours | Success and failure, by address | `search` |
| `web_requests` | address or host, hours | Counts by path and answer code | `search` |
| `asset_context` | entity | Tier, owner role, protection | `assets/` |
| `rule_explanation` | rule id | What it looks for, usual wrong alerts | `detection/rules.toml` |
| `similar_incidents` | incident | Verdicts given by people | `cases/store.py` |

P5 adds `listed_address` and `asset_vulnerabilities`.

**The registry checks each call on the server:** is the tool known; may this run use it; do the arguments fit; does the entity belong to **this incident** or to something that a tool of this run has returned; is there budget left. A refusal is a step in the ledger, too.

**Whose rights?** A run acts for the person who started it, or for the system when it starts by itself. It never sees more than masked fields. Raw text is never given to a model.

## Names and tokens

The model sees `host_3`, not the name. It must use the same token in its next question. The registry changes tokens to real values inside ICD, and masks the result again with **the same** map. The map grows during a run and is stored as today (`masking_maps`).

## Ledger

`investigations`: id, incident, state, started by, model, prompt version, tool version, limits, used tokens and seconds, evidence digest, result report.

`investigation_steps`: run, number, kind (`fixed`, `tool`, `model`, `refused`, `check`, `person`), tool, arguments (masked), short result, ids of returned events, SHA-256 of the full input and output, duration, tokens, error. A step cannot be changed later: the database account gets no right to update it, as for the audit trail.

Written **before** the next step starts. If the ledger cannot be written, the run stops. When the run ends, the hash over all steps goes into the audit chain.

After a crash, a new worker reads the steps and continues. A finished tool step is not repeated.

## Limits (first values, to be measured)

| Limit | Start value | When reached |
|---|---|---|
| Tool calls | 12 | Conclude with what is there |
| Time | 5 minutes | same |
| Tokens per run | 40,000 | same |
| Tokens per day | set by the administrator, 0 = no limit | New runs use the fixed steps only; shown on the dashboard |
| Tool | 5 seconds, 200 rows | Result says it was cut |
| Model call | 60 seconds, 2 tries | Second model, if set; then a person |

The decision window of 60 seconds stays apart. A long investigation never delays it: the short analysis of today still runs first.

## Answer

| Part | Rule |
|---|---|
| What happened | Each sentence cites events of the run |
| Technique | Must exist in ICD's list and be supported by a rule or a cited event |
| Explanations considered | At least two, one of them harmless, each with evidence for and against |
| **Unknown** | Required. "No data for this time" is a valid answer; an empty list is refused if a tool found nothing or was cut |
| Suggested next step | From the fixed list of actions; text only |
| Certainty of the model | Shown as the model's own words, never mixed with ICD's evidence confidence |

The existing checks run on it. An unsupported statement refuses the answer; it is not only marked.

## Hostile text in logs

Log text is data in a marked block, cut to a length, control characters removed. The strongest protection is not the prompt: the tools can only read, only near this incident, and the answer cannot do anything. Tests put orders to the model into user names, web addresses and Wazuh fields.

## Models

`Generator` in `analysis/backends.py` stays the one interface, with a new method for tool use. Any server with the OpenAI form works, on your own machines. Not every small model can call tools: the check at start asks the model for one test call, and without it ICD uses the fixed steps and one answer. A price per 1,000 tokens comes from the configuration; without it the page says "not measured".

Prompts keep their version number and hash in files that go through review, as today.

## How we will know that it is better

| Step | What |
|---|---|
| Set | 30 incidents: attacks from the test logs, harmless look-alikes, thin evidence, hostile text. Expected facts written by two people **before** the first run |
| Compare | One answer (today) against the investigator, same model, three runs each |
| Count | Expected facts found; unsupported statements shown; harmless called an attack; "unknown" said when it is unknown; tokens; seconds |
| Rule | It becomes the default only if it finds more facts **and** shows no unsupported statement |

Until then the page is marked "experimental". No number exists today for prompt v3 with a real model.
