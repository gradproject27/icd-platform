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
| `recovery_time_minutes`, `recovery_point_minutes` | How long it may be down, and how much data may be lost. Shown to people; not used in the score |
| `hostnames`, `fixed_ips`, `dynamic_ips` | Its names and addresses, separated by `;` in the CSV |

A Risk Owner or a Platform Administrator may change the register. Every change makes a new version, keeps the old one, and is audited.

## CSV import

One row per asset, on the Assets page or `POST /assets/import`. **All or nothing:** one bad row and nothing is stored, and the answer lists each bad row. Importing the same file again changes nothing.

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

- **Risk.** Tier 1 and 2 count as high business impact, tier 3 moderate, tier 4 low (`[impact.tiers]` in `risk.toml`). This mapping is a proposal that the organisation's risk owner must confirm. An unknown asset counts as the worst case.
- **Response.** The safety gate ([response-workflow-spec.md](response-workflow-spec.md), section 7a).

## Limits

- Registering an asset changes incidents scored **after** it. Stored incidents keep their score and the register version they used. Import the register before the first upload.
- An incident takes the impact of its most important asset. So an incident on tier 3 or 4 assets alone cannot reach High (70) with `risk-v0.2`.
- There is no automatic discovery and no import from a CMDB.
