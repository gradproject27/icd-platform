# Market validation plan

29 December 2026. **Nothing here is a result.** No interview has been held, and no price or demand is known.

## Ideal customer (hypothesis)

- 50 to 250 employees, one to five people responsible for security, often shared with IT.
- Already runs Wazuh, another SIEM or an EDR.
- Has a reason to keep logs in-house: a regulator, a contract, or company policy.
- Can run Docker on one Linux server.

**Not a fit:** a company with no logs at all, a round-the-clock SOC of ten people or more, or a company that is happy to send its logs to a cloud service.

## Hypotheses

| ID | Hypothesis | It is wrong if |
|---|---|---|
| H1 | Deciding which alerts matter costs these teams more time than detecting them | fewer than 6 of 10 name it, unprompted, among their three largest problems |
| H2 | Security data may not leave their network | fewer than 6 of 10 have a rule or contract that says so |
| H3 | They do not trust AI text without visible evidence | fewer than 6 of 10 ask how a statement can be checked |
| H4 | They must show later who decided what, and why | fewer than 5 of 10 had to do so in the last year |
| H5 | They can keep a list of their 50 most important systems | fewer than 5 of 10 have one or could write it in a day |
| H6 | They will not allow automatic action on critical systems | fewer than 7 of 10 say so |
| H7 | They would pay for a self-installed tool | fewer than 3 of 10 can name a budget and who approves it |

The limits are choices made before the interviews, so that the answers cannot move them. Ten interviews show patterns. They do not prove a market.

## Interview guide (30 minutes)

Ask about the past, not about ICD. Show the product only at the end.

1. Tell me about the last alert that worried you. What did you do, step by step?
2. How did you decide whether it was important? What did you look at?
3. How long did it take, and who else was involved?
4. How do you know which systems matter most? Is that written down?
5. Has anyone ever asked you to explain a past decision? What did you show?
6. Which tools do you have, and which do you really open every day?
7. Where may your logs be stored? Who made that rule?
8. Have you tried an AI tool for security work? What happened?
9. What may happen automatically on your network, and what never?
10. What did you last buy for security? Who agreed, and how long did it take?
11. (After a five-minute demonstration) What would stop you from using this next week?

Do not ask "would you use this?" or "would you pay for this?". People say yes to be kind.

## What they do today (to check)

Nothing or a mailbox; Wazuh or another SIEM on its own; a managed security provider; an open-source tool such as DFIR-IRIS or AiSOC; a general AI chat. For each: why was it chosen, and what is missing?

## On-premise needs to ask about

Server size, no internet access, proxy, own certificate, single sign-on, backup tool, update window, who may see raw logs, and how long records must be kept.

## Pilot

**Before it can start:** an input from the customer's own tool, and an outside look at security. Neither exists yet.

1. Agree the goal, the data and the end date in writing. All actions stay simulated.
2. Install on the customer's server. Record the time it takes.
3. Import the asset list; the risk owner confirms the tiers.
4. For two weeks, ICD works beside the normal process and replaces nothing.
5. Each week, compare ICD's order of importance with the analyst's own, incident by incident.
6. Close with an interview, and delete the data.

| Measure | Goal (chosen in advance) |
|---|---|
| Installed by the customer from the document alone | at most half a day |
| Incidents where the analyst agrees with the level | at least 80% |
| Incidents the analyst calls serious and ICD called Low | 0 |
| AI statements the analyst finds wrong | at most 5% |
| Median time from opening an incident to a decision | lower than before, measured on the same kind of case |
| Still opened by the analyst in week two, without a reminder | at least 3 days |

## Go or stop

- **Go to a pilot** when H1, H2 and H3 hold and at least two organisations agree to a date.
- **Change direction** when H2 fails (the on-premise reason is gone) or H3 fails (the evidence reason is gone).
- **Go to a paid offer** when two pilots meet the goals and one asks to continue.
- **Stop** when fifteen interviews give no pilot.
