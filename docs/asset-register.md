# Asset register

What the organisation owns, how critical it is, and which asset an event is about. Code: `backend/app/assets/`; table: migration `0012`; page: `/assets`.

## Fields

| Field (and CSV column) | Meaning |
|---|---|
| `asset_id` | Your own stable name for the asset, for example `srv-erp-01` |
| `owner`, `business_function` | Who answers for it, and what the business uses it for |
| `criticality_tier` | 1 (most critical) to 4 |
| `environment` | for example `production` |
| `protected` | `true`: ICD never acts on it without a person, whatever its tier |
| `recovery_time_minutes`, `recovery_point_minutes` | RTO: how fast it must be restored. RPO: how much data may be lost. Not used in the score |
| `hostnames`, `fixed_ips`, `dynamic_ips` | Its names and addresses, separated by `;` in the CSV |

A Risk Owner or a Platform Administrator may change the register. Every change makes a new version, keeps the old one, and is audited.

## Business profile

The facts behind the tier. A profile is optional, but it is complete or refused. The rules are in `backend/app/assets/profile.py` (`impact-v1`).

| Field (and CSV column) | Meaning |
|---|---|
| `service` | The business service, such as Payments |
| `data_class` | The most sensitive data it holds. Gives **confidentiality** |
| `integrity` | `very_low` to `very_high`: the damage that wrong data would cause |
| `max_downtime_minutes` | MTD: the longest the business can be without it. Gives **availability** |
| `catch_up_minutes` | WRT: time to check and catch up after it is restored |
| `copy_interval_minutes` | How often its data is copied |
| `depends_on` | Asset IDs it cannot work without |
| `standards` | Such as PCI DSS |

| Level | Data | Longest downtime | Tier |
|---|---|---|---|
| Very high | `payment`, `customer_personal` | 1 hour | 1 |
| High | `staff_personal`, `credentials` | 4 hours | 2 |
| Moderate | `limited_personal`, `internal`, `encrypted_copies` | 24 hours | 3 |
| Low | `public` | 72 hours | 4 |
| Very low | `synthetic` | longer | 4 |

The **impact** is the highest of the three, and it gives the tier. ICD refuses a change that breaks one of these rules:

1. RTO + WRT is above MTD.
2. The data is copied less often than the RPO needs. This is separate from rule 1.
3. The asset needs another one that is missing, has no profile, or may stay down longer.
4. The tier does not match the impact.

**Confirmation.** Only a Risk Owner confirms an impact, with a reason: `POST /assets/{id}/confirmation`. It is audited and becomes a version of the asset. When the impact, one of its parts or the tier changes later, the status becomes `changed` until it is confirmed again; the last confirmed rating is kept. A Risk Owner may confirm a value they entered themselves. The history shows both steps.

**The company.** `GET /business-profile` gives the company, its services, the assets that wait for confirmation, and the single points of failure (an asset whose stop also stops two or more others). An installation has one company.

**For other tools.** `GET /assets/profile` gives each asset with its tier, MTD, RPO and standards. It needs a signed-in account; there is no machine account yet.

**Demo company.** [fixtures/company/assets.csv](../fixtures/company/README.md): an invented online shop with 5 services and 12 assets.

**The risk score does not use the profile or the confirmation yet.** It reads the tier, as before. The NIST SP 800-30 calculation that uses them is the next step.

## CSV import

One row per asset, on the Assets page or `POST /assets/import`. **All or nothing:** one bad row and nothing is stored, and the answer lists each bad row. Importing the same file again changes nothing. The profile columns are optional. A row without them keeps the stored profile, and its tier must still match.

```csv
asset_id,owner,business_function,criticality_tier,environment,protected,recovery_time_minutes,recovery_point_minutes,hostnames,fixed_ips,dynamic_ips
srv-erp-01,Finance,Accounting,1,production,true,60,15,erp-01,10.0.0.10,
pc-044,Sales,Laptop,4,production,false,,,pc-044,,10.0.5.44
```

## How an event finds its asset

| Case | Result |
|---|---|
| Its host name or fixed address belongs to one asset, valid at the event's time | `matched` |
| Only an address that may change (DHCP, NAT) fits | `uncertain`: shown, never used to lower a score or to act |
| Names that point to different assets | `ambiguous`: no asset is picked; still protected if any candidate is |
| Nothing fits | `unknown` |

## What it changes

- **Risk.** The impact that the Risk Owner confirmed is the business impact in the incident's risk ([method](correlation-and-risk-design.md), section 9B). A changed rating that waits for confirmation does not count yet: the last confirmed one does. An asset that is not registered, not certain or never confirmed counts as High, and the incident says that this was assumed.
- **Verified weaknesses.** See below. They raise the harm of an attack that uses them.
- **Open incidents.** Confirming an impact rates every undecided incident of that asset again, in the same transaction. A decided incident keeps the risk that the decision was based on.
- **Response.** The safety gate ([response-workflow-spec.md](response-workflow-spec.md), section 7a). An asset without a confirmed impact is never acted on automatically.

## Weaknesses

The page Vulnerabilities holds what a scanner or a person reported: a CVE, or a CWE class for a flaw in the company's own code.

| State | Effect on the risk |
|---|---|
| Reported, not verified | None, however serious it is |
| Verified, and the attack uses it | One level more harm, unless the attempt was blocked |
| Verified, accepted | The same: accepting a weakness does not repair it. It is accepted on the [risk register](risk-register.md) only |
| Repaired | None for attacks after the day of the repair. Earlier attacks keep it |

- **To verify** needs the way it was checked, and names the attacks that use it: ICD's detection rules or ATT&CK techniques. An alert of another tool that names the CVE is found by itself.
- Verifying, taking it back, or a repair rates the undecided incidents of the asset again.
- A repaired weakness that a scan finds again must be verified again.
- **CSV import:** `asset, cve, title` and `severity` or `cvss`; optional `epss`, `verified` (yes), `evidence`, `attacks` (separated by semicolons). Example: [weaknesses.csv](../fixtures/company/weaknesses.csv).
- ICD does not scan, and does not fetch CVSS or EPSS from the internet.

## Limits

- Registering an asset does not change the stored incidents. Confirming its impact does.
- There is no automatic discovery and no import from a CMDB.
