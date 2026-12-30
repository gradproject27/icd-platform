# Blind rating

30 December 2026. Page `/blind-rating`. Code: `backend/app/soc/ratings.py`, migration 0023. It answers one question: do people agree with ICD's risk levels? **Nobody has rated yet, so ICD's accuracy is not known.**

## How to run a round

1. The Security Manager starts a round. ICD picks the newest incidents, the same number of each level where it can, or takes a list of IDs. Take 30 or more.
2. At least three people (Analyst, Manager or Risk Owner accounts) rate every case with one of the five levels. The one who started the round cannot rate.
3. The Security Manager closes the round. This is possible only with three people who rated everything. Then everybody who may read risks sees the results.

The demo company has 32 written incidents for this: [fixtures/company](../fixtures/company/README.md). They were written by the same people who built the method, so a round over them says less than a round over real incidents.

## What a rater sees

The masked events with the rules that found them, and what people wrote in the asset register: function, service, data, longest downtime. Not shown: the incident ID, ICD's score, level and reasons, the confirmed impact and tier, and the ratings of others. ICD's level is frozen at the start.

A rater who looks for the incident on another page can still find ICD's level. Ask the raters not to.

## Results

| Figure | Meaning |
|---|---|
| Same level | Share of cases where ICD and the middle of the raters are equal, with a 95 % interval (Wilson) |
| At most one level apart | The same for a difference of one level |
| Weighted kappa | Cohen's kappa with quadratic weights over five levels: 1 is full agreement, 0 is chance |
| Kappa between people | The mean of all pairs of raters. ICD cannot be expected to agree more with people than they do with each other |
| ICD lower than people | The dangerous side. Look at each of these cases |

With an even number of raters the higher of the two middle levels counts. Below 30 cases the page says that the figures are too few for a statement.

ICD never fills in a rating, and a result never changes the method. If people disagree with ICD, C3 decides what to change.
