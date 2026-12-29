# Interface specification

29 December 2026. What the dashboard shall become. "works" and "part" describe today; everything under "To add" is **not built**. The look is ICD's own (`frontend/src/styles/tokens.css`). Nothing is taken from AiSOC: no layout file, colour, icon, text or name.

## Principles

1. **The answer first, the evidence one click away.**
2. **Keep the place.** A row opens beside the list. Going back shows the same filter and row.
3. **One number, one meaning.** Detection confidence, evidence confidence and business risk have their own label and never share a bar.
4. **Say what is missing.** "No data", "not measured", "not set up" and "failed" are four different states.
5. **No page without a working source of data.** A planned area does not appear in the menu.

## Menu

Four groups stay, with at most 18 entries, and each role sees only its own. Status pages come under Administration.

| Group | Entries after P7 |
|---|---|
| Monitor | Overview, Alerts, Incidents, Cases, Reports |
| Investigate | Hunt, AI activity, Entities, Assets, Threat intelligence |
| Respond | Review queue, Response center |
| Administration | Sources, Detection rules, Audit log, System status, Configuration, Users |

Upload moves into Sources. AI use and cost is a tab of AI activity. Ctrl K opens a search over pages, incidents, alerts, assets and entities, with the same rights as the pages.

## The 23 areas

| # | Area | Today | State | Question it answers | To add | Milestone |
|---|---|---|---|---|---|---|
| 1 | Security operations overview | Overview | part | What needs me now? | Trend of alerts and verdicts, sources that are silent | P4, P2 |
| 2 | Alerts | Alerts | part | Which finding first? | Side panel, saved views, filters in the address | P4 |
| 3 | Incidents | Incidents | part | Which case first? | Parts of one attack as one line; side panel | P1, P4 |
| 4 | Investigation workspace | Incident page | part | The 11 questions below | New layout | P4 |
| 5 | AI agent activity | AI analysis | part | What runs now, what failed? | Runs with steps, stop button | P3 |
| 6 | Evidence explorer | Evidence list on the incident | part | Which line proves this? | Statement and line next to each other | P4 |
| 7 | Investigation timeline | Incident page | part | In which order? | One line of time for events, alerts, AI steps and decisions | P4 |
| 8 | Entity and relationship graph | Entity graph | works | Who talked to whom? | Opens in the workspace; a table shows the same | P4 |
| 9 | Assets | Assets | works | How important is this machine? | Suggested assets, known weaknesses | P5 |
| 10 | Detection rules | Detection rules | part | What do we look for? | Hits and wrong alerts per rule | P5 |
| 11 | Threat intelligence | - | new | Is this address known? | Lists with source, age and matches | P5 |
| 12 | Vulnerabilities | - | new | Is this machine weak? | At the asset, no own menu entry at first | P5 |
| 13 | Connectors | Upload | new | Where do logs come from? | List of sources, form, test before saving | P2 |
| 14 | Integration health | - | new | Is anything silent? | Last success, delay, last error, at each source | P2 |
| 15 | Response center | Response center | works | What was done? | Preview, check and undo for each adapter | P6 |
| 16 | Approval queue | Review queue | works | What waits for my decision? | Second person, sorted by deadline | P6 |
| 17 | Cases | Cases | part | What is my work today? | Tasks, target times | P6 |
| 18 | Reports | Incident report | part | What happened this month? | Report over a period | P7 |
| 19 | Audit | Audit log | works | Who did what? | Export with check file | P7 |
| 20 | AI usage and cost | - | new | What does the AI use? | Tokens, time, limit, price if known | P7 |
| 21 | System health | - | new | Does ICD work? | Queue, lanes, disk, backup, model | P7 |
| 22 | User and role administration | Users | works | Who may do what? | Second factor; table of rights | P7 |
| 23 | Platform settings | Configuration (read only) | part | How is ICD set? | Stays read only for rules and risk, because they go through review | P7 |

## Investigation workspace

Today the incident is one long page and six other pages. With 45 events it is about 8,800 pixels high. It becomes one screen with three parts.

```
+--------------------------------------------------------------------------+
| inc-…  Repeated sign-in failures, then success      HIGH 78   waits 0:41 |
| Owner  State  First and last seen             [Decide] [More]            |
+----------------+--------------------------------------+------------------+
| SUMMARY        |  Timeline | Evidence | AI steps |     | SELECTED         |
| What happened  |  Graph | Case | Audit                | Event, asset,    |
| Why detected   |                                      | statement or     |
| Assets         |  one line of time, groups of equal   | step with all    |
| Risk, why      |  events can be opened                | its fields       |
| Unknown        |                                      |                  |
| Suggested step |                                      | [cited by …]     |
+----------------+--------------------------------------+------------------+
```

| Question | Place | Data |
|---|---|---|
| What happened? | Summary, first line | Report that passed the checks; without it, the title from the rules |
| Why was it detected? | Summary | Alerts, rule, reason of each link |
| Which assets? | Summary | Asset register, with "not in the register" |
| Which evidence? | Evidence | Cited events |
| What did the AI look at? | AI steps | Ledger (P3) |
| Which tools? | AI steps | Ledger (P3) |
| What is uncertain? | Summary, "Unknown" | Report and cut tool results |
| What is the risk now? | Header, with the reasons on click | Risk assessment |
| What is recommended? | Summary | Dry run of the response |
| Who must approve? | Button "Decide" | Safety gate |
| What happened after it? | Timeline, Audit | Response actions, audit |

Equal events in a row become one line with a count. The first screen loads at most 100 lines. Until P3 is done the tab "AI steps" is absent, not empty.

Below 1,100 pixels the right part opens over the page; below 700 the three parts are tabs. The decision stays visible at the bottom on a phone.

## Parts

| Part | Rules |
|---|---|
| Table | Fixed header, sort by server, choose columns, 25 to 100 rows, arrow keys and Enter; numbers right |
| Side panel | 420 to 560 pixels, closes with Esc, the focus goes back to the row, its address can be shared |
| Risk mark | Word and number, never only a colour |
| Time | Local, exact in UTC on hover; "3 min ago" only up to one day |
| Filter | In the address, shown as chips, one click removes all |
| Dangerous step | States target, effect, duration and "simulated"; needs a reason; never the first button |
| Chart | Only when a table is not clearer; numbers can be opened as a list |
| Token of a name | Shows the real name only to roles that may see it |

## States for each page

Loading (shape of the page), empty (why, and what to do), no hit for the filter, no permission (menu entry absent, address explains), old data (time of the last answer), failed (what, try again, number for support), part of the data missing.

## Look

Existing colours, light and dark, with checked contrast. Text 14 pixels, tables 13, small labels 12, never less. Distances in steps of 4. One accent colour for actions; red, orange, yellow and green only for state. Movement up to 150 ms, none if the system asks for less.

## How it is checked

- Every page: keyboard only, 390, 768 and 1440 pixels, both themes, all states, all five roles.
- axe finds no serious fault. A test with a screen reader by a person: **not done yet**.
- Five tasks by at least three people who have not built it: find the most urgent incident, say why it was detected, find the proof of a statement, decide, find who decided last. Time and errors are written down, before and after.
- Size: the workspace shows its first content in under 1 second with 500 events on the test machine. **To be measured.**
