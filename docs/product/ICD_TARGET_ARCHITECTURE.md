# Target architecture

29 December 2026. A design, nothing here is built unless it says so. It starts from [today's architecture](ICD_ARCHITECTURE_ASSESSMENT.md) and closes the gaps of the [capability map](AISOC_TO_ICD_CAPABILITY_MAP.md).

**Decision: one application in modules, one PostgreSQL, Docker Compose.** No new service is needed for any milestone up to P7.

## Picture

```mermaid
flowchart TB
  subgraph Sources
    F[File upload] 
    WF[Watched folder: new]
    WZ[Wazuh index: new]
    PU[Push with token: new]
  end
  subgraph worker[worker: ingest lane]
    C[Collector and position: new] --> P[Parse and normalize]
    P --> E[Enrich: asset, listed addresses new]
    E --> DE[Detect]
    DE --> CO[Correlate]
    CO --> RI[Risk by formula]
  end
  F --> P
  WF --> C
  WZ --> C
  PU --> P
  RI --> Q[(PostgreSQL: records, queue, ledger)]
  subgraph ai[worker-ai: AI lane]
    INV[Investigator: new] --> TR[Tool registry: new]
    INV --> CH[Checks: citations, form, injection]
  end
  Q --> INV
  TR -->|read only| Q
  INV --> MO[Model server]
  CH --> Q
  Q --> API[api: rights on every route]
  API --> UI[Investigation workspace]
  UI --> AP[Person decides]
  AP --> SG[Safety gate] --> SI[Simulated response]
  SI --> CA[Case and report]
  CA --> AU[Audit chain]
```

## Modules after P7

| Module | State | New work |
|---|---|---|
| `sources` | new | Definition, encrypted secret, position, health of each source |
| `ingest` | exists | Formats Suricata and Windows events; same job path for all sources |
| `enrichment` | new | Listed addresses and domains; known weaknesses of an asset |
| `detection` | exists | Import of single-event Sigma rules; share of wrong alerts per rule |
| `correlation` | exists | Group for the parts of a large attack |
| `search` | new | Safe questions over `events`; used by the hunt page **and** by the AI's tools, so both have the same limits |
| `investigation` | new | Run, ledger, tools, budget. See the [design](ICD_AI_INVESTIGATION_DESIGN.md) |
| `analysis` | exists | Checks, masking and model access are used by `investigation` |
| `response` | exists | Form of an adapter; second person |
| `cases` | exists | Tasks, target times |
| `metrics` | new | Numbers over time, without names |

**Rule for dependencies.** New modules use `contracts` and `db`, never `api`. The shared types that inner modules take from `api.schemas` today move to `contracts` step by step, when a file is touched anyway.

## Main flows

**Live source.** The collector reads from its stored position, writes the events and the new position **in one transaction**, and then queues detection. A crash repeats a read, and the existing check for repeats removes it.

**Detection over live data.** Today a rule looks at one upload plus events already stored. With live data the job runs per batch, over the batch and the longest window before it, in event time. That is needed for findings M9 and M10, so they are repaired first.

**Incidents that grow.** Correlation also starts per upload today: 300 failed sign-ins in one file give 1 incident; the same lines in five files gave 5 incidents and 5 alerts (measured on 29 December 2026). A live source would make this happen all the time. So new events must join an open incident with the same host, address pair or account within the time window, with a new risk assessment and a line in the history. If a decision was already made, or the incident is closed, a new linked incident starts instead. This comes **before** the first connector.

**Search.** The caller chooses fields from a fixed list; the server builds the query with parameters. Free SQL does not exist, for people and for the AI. Limits: time range required, 1,000 rows, 5 seconds.

## New tables

| Table | Holds | Milestone |
|---|---|---|
| `incident_groups` | Parts of one attack | P1 |
| `sources`, `source_runs` | Settings, position, last success, last error | P2 |
| `investigations`, `investigation_steps` | Run and ledger | P3 |
| `saved_views` | Filters per person | P4 |
| `intel_lists`, `intel_entries`, `vulnerabilities` | Imported lists with source and date | P5 |
| `case_tasks`, `response_approvals` | Tasks; first and second approval | P6 |
| `metric_points` | Numbers per hour | P7 |

All changes only add tables or columns that may be empty. Going back one version is then possible without loss of old data.

## Rejected parts

| Part | Used for in AiSOC | Need in ICD | Instead | When to look again |
|---|---|---|---|---|
| Kafka | Joining services | One application, no services to join | Queue in PostgreSQL (exists) | Measured rate above what one worker can do |
| ClickHouse, OpenSearch | Search over all events | Search over days or weeks on one server | PostgreSQL with indexes, then partitions per month | Search above 2 s at the pilot's real volume |
| Neo4j | Paths between things | Links inside one incident | Tables and recursive queries | A question from an analyst that tables cannot answer |
| Qdrant | Similar cases by meaning | Few cases at first | Same hosts, accounts, rules (exists) | Hundreds of closed cases with verdict |
| Redis | Windows, incidents | Windows are computed over stored events | PostgreSQL | - |
| Kubernetes | Many machines | One machine | Compose | - |
| Several agents | Different roles | Not shown to be better | One investigator | A fixed set of incidents shows a gain that is worth the cost |

## Security boundaries that stay

One permission check for all routes. Raw text only by right and with an audit record. The database account of the application cannot change the audit trail. The network of the ingest worker has no way out.

**One boundary changes:** a collector that calls Wazuh needs a way out. It gets its **own** small worker lane, `worker-sources`, in its own network. The database stays closed. This is the same image, started a second time, not a new service. Addresses of a source are fixed by the administrator and checked again after name lookup, so a source cannot be pointed at the database or at the machine's own services.

## Memory

| Part | Today, idle (measured) | Limit in Compose |
|---|---|---|
| All five containers | about 280 MB | 10.3 GB together |
| `worker-sources` | not built | 1 GB planned |
| Model server | outside of ICD | Not part of the 16 GB plan; its need depends on the model and was not measured |
