# User guide

29 December 2026. How to work with ICD in the browser. To install it, read [ON_PREMISE_DEPLOYMENT.md](product/ON_PREMISE_DEPLOYMENT.md). The pictures show the synthetic example logs from [fixtures/logs](../fixtures/logs/README.md).

**Two things to know first.** Every response in ICD is a simulation: no host, account or firewall is changed. And the AI only explains; rules find the attack, a formula sets the risk, and a person decides.

## 1. Sign in

Open the address of your installation (on your own computer: http://localhost:8080). Your administrator gives you a name and a first password. ICD asks you to choose your own, with at least 12 characters. You are signed out after 30 minutes without use.

| Your role | Your work |
|---|---|
| Security Analyst | Upload logs, investigate, decide on a response, work on cases |
| Security Manager | Hand out cases, record verdicts, close, create reports |
| Risk Owner | Say which assets are important, confirm their business impact, and sign or refuse the acceptance of a risk that somebody else proposed |
| Auditor | Read everything, check the audit trail and reports |
| Platform Administrator | Accounts, assets, uploads. Does not see incidents |

The menu shows only what your role may use.

## 2. Tell ICD what is important

**Assets & Hosts**, for a Risk Owner or an administrator. Add each server with its tier (1 is the most important) or import a CSV file ([format](asset-register.md)). Do this before the first upload: a later change does not change old incidents. An unknown server counts as important. With a business profile, ICD works out the tier from the data and the recovery limits, and the Risk Owner confirms it.

## 3. Bring in logs

**Upload.** Choose the kind of file, then the file.

| Kind | File |
|---|---|
| `linux-auth` | `/var/log/auth.log` or `/var/log/secure` |
| `web-access` | Access log of nginx or Apache. ICD asks for the name of the server, because the log does not hold it |
| `windows-events` | Windows events, one JSON object per line, for example from NXLog |
| `wazuh-alerts` | `alerts.json` of Wazuh |
| `fortigate` | FortiGate firewall log (key=value lines, for example from syslog) |
| `suricata` | `eve.json` of Suricata |

The page follows the work and then shows how many lines were read, stored and set aside. A line that cannot be read is kept with the reason. You may upload the same log again when it has grown: lines that ICD already has are not counted twice.

## 4. See what needs you

The **Dashboard** counts incidents, alerts and open decisions. Every number opens the list behind it.

![Overview](images/user-guide/overview.png)

- **Alerts:** one finding of one rule. Filter by severity, rule or tool.
- **Incidents:** alerts and events that belong together.
- **Cases:** incidents as work: mine, without an owner, all.
- **Investigation Queue:** incidents that wait for a decision.

The time range at the top applies to every page that counts or lists. Press **Ctrl K** to find a page, an incident, a host or an address, and **?** to see all keys. What the other pages do is in [console.md](console.md).

## 5. Read an alert

An alert says what the rule looks for, what to do, and when it is harmless. Click a log line to see the original text. Each view of an original line is recorded.

![An alert](images/user-guide/alert.png)

## 6. Investigate an incident

![An incident](images/user-guide/incident.png)

| Tab | What it answers |
|---|---|
| Details | What was detected, in which order, on which asset, and why these events belong together |
| AI report | A summary in words. Each statement names the events it rests on; click one to check it. What was observed, what is likely and what is only a hypothesis stand in separate lists |
| Explanation | Why this risk: how certain the attack is, whether it did harm, what the asset is worth to the business, and what was assumed. Also why there is or is no countdown |
| Tasks and playbooks | What still has to be done, by a playbook or by your own list, and deadlines for reports |
| Copilot | Answers to your questions about this incident, each statement with the events it rests on. Needs a language model |
| Entity graph | Which address touched which host and account |
| Audit trail | Who did what, and when |
| Incident report | The file for a manager or an auditor |

**Three numbers that mean different things**

| Number | Question |
|---|---|
| Trust in a rule | How often is this kind of alert right? |
| Evidence confidence | Do the events support what the AI wrote? 100% does not mean that the conclusion is true |
| Risk | How much does it matter here? |

When the AI is not reachable, the incident is still there with its alerts and its risk, and you can decide. **AI Analysis** lists every analysis, also the failed ones.

## 7. Take the case

In the box **Case**: choose **Assign to me**. If a colleague was faster, ICD tells you and changes nothing. Write notes while you work. A saved note cannot be changed or deleted.

## 8. Decide

Only a Security Analyst decides. Open **Pending decision**. The dry run shows what each response would act on, how it is undone and whether a person must decide.

![Dry run and decision](images/user-guide/decision.png)

Approve, choose another response, reject, or say that no response is needed. An important or protected asset needs a written reason. If you see a countdown, it ends after 60 seconds. ICD then acts by itself, in the simulation, only when the target is known, not protected, of tier 3 or 4 and has a confirmed impact. In every other case it does nothing and asks a person.

**Response Center** lists all simulated actions and blocks.

## 9. Close

Choose a verdict and write what was found and done.

| Verdict | Use it when |
|---|---|
| True positive | It was an attack |
| Benign true positive | It happened as reported, but was allowed, for example a planned test |
| False positive | The alert was wrong |

An incident cannot be closed without a verdict. A closed incident can be opened again with a reason.

## 10. Report and check

**Incident report**, then **Create the report**. Print it, save it as PDF, or download the JSON file. The file holds real names; treat it as confidential.

![Incident report](images/user-guide/report.png)

An auditor opens **Audit Log** and can check two things: the **chain** (was any record changed?) and a **report file** (is it exactly what ICD created?). The check of a file happens in the browser and needs HTTPS, or `localhost`.

## 11. After the incident, and governance

- **Personal data exposed?** Open the incident, tab **Tasks and playbooks**. A manager or Risk Owner confirms the breach, and the clocks for the reports start ([details](after-the-incident.md)).
- **Learn from it.** Tab **Review**: ICD drafts what went well and what to improve, the team adds the cause and the actions, a manager approves.
- **Laws, policies, AI models and budget** are on **Governance** ([details](governance.md)).
- **Do people agree with ICD?** On **Blind Rating** three or more people rate incidents without seeing ICD's level ([details](blind-rating.md)).

## When something is not as expected

| You see | Reason |
|---|---|
| An upload gave no new incident | Its events may have joined an open one. The incident shows the number of log files, and its audit trail has a line "Incident updated" |
| An upload gave no incidents | No rule matched. Look at the counts and at the lines set aside |
| "Already uploaded" | The same file of the same server is there; follow the link |
| Risk is High for a small server | It is not in the asset register, so ICD assumes the worst |
| The report text starts with `[STUB]` | No real model is connected; ask your administrator |
| You were signed out | 30 minutes without use, or your account was changed |
