# Claude spec — Passing depth section (QB tab)

## Standards header (read first, applies to the whole task)

- You are building in repo **daboodah-oss/iu-report** (renamed from iu-qb-report on 2026-10-17; the site is https://iu.daboodah.com/).  Confirm this session can see and push to it before writing code; if it cannot, say so immediately and stop — no patches or manual steps for Jeff.
- Work on your own feature branch and push it.  Do NOT merge to main.  Report the actual branch name (cloud sessions auto-name branches).
- No manual steps for Jeff.  Follow ai-build-standards v5.3 and this repo's AGENTS.md, including its contributor conventions and the render-verify rule (a rebuilt page is verified by executing it, never by byte comparison alone).
- One prerequisite is already handled outside this task: the repo secret `CFBD_API_KEY` (CollegeFootballData API) will be present in Actions secrets before your branch runs.  If a run fails with an auth error naming that secret, stop and report it rather than working around it.
- Final report: branch name, what you built, the coverage and reconciliation numbers you actually measured for each QB season, and every acceptance check below pass/fail from real runs.  Do not claim a check passed that you did not run.

## What this adds (the reader's view)

A new **Passing depth** section on the QB tab, between the Compare section and the Game logs section, added to the QB tab's jump nav.  For each of the report's three comparison quarterbacks (the current Indiana starter, Mendoza 2025, Rourke 2024), through the same number of games as the rest of the QB tab (the report's standing equal-games rule):

- **Average depth of target (aDOT)** — the headline number, one decimal.
- **Attempt share by depth bucket** — Behind the line (air yards < 0), 0–9, 10–19, 20+.  Shares are of location-eligible attempts (see Definitions).
- **Completion % and yards per attempt inside each bucket.**
- A **cumulative aDOT by game** line chart in the page's existing compare-chart style (toggle chips with the tight underline treatment, sticky tap tooltips, the three QBs in their usual colors/styles).
- A short context line: the FBS median aDOT for the current season and the current QB's national rank if computable from the same source (see Source), labeled with the source and the through date.

The section follows the page's design system throughout: collapsible chip categories where the other compare charts have them, tables keep their line swatches, leaderboards and lists in rank order.  If a QB season does not clear the coverage gate below, that QB is simply absent from this section (the rest of his tab is untouched) and a data note says so, using the page's existing notices mechanism.

## Source: CollegeFootballData (CFBD) passing API

Base: `https://api.collegefootballdata.com`, Bearer auth with the `CFBD_API_KEY` secret.  Endpoints:

- `GET /passing/players/season?year=<season>&team=Indiana` — find each comparison QB's CFBD `playerId` for his season; also gives season `averageDepthOfTarget`, `totalAirYards`, `attempts`, and `airYardsAttemptsAvailable` for the sanity cross-check below.
- `GET /passing/players/games?year=<season>&team=Indiana` — per-game rows (gameId, week, opponent, attempts, totalAirYards, averageDepthOfTarget, airYardsAttemptsAvailable).  These drive the equal-games cutoff and the cumulative aDOT chart.
- `GET /passing/plays?year=<season>&team=Indiana` — per-attempt rows: `airYards` (nullable), `outcome`, `totalYards`, `yardsAfterCatch`, `isSpike`, `isThrowaway`, `isIntentionalGrounding`, `locationAnalysisEligible`, passer identity.  These drive the bucket table.  Filter to the QB and to his first N games (the report's game order in data/games.json decides which games count; postseason games count, matching how the rest of the report treats the season — confirm against games.json and note what you found).
- `GET /passing/players/season?year=<current season>` (all FBS) — only if needed for the context line's median and rank.

Definitions (print them in the page's Method section):

- **aDOT** for a span of games = total air yards on attempts with charted air yards ÷ attempts with charted air yards (CFBD's `averageDepthOfTarget` already computes exactly this; use the per-game rows summed, not the full-season figure, so the equal-games cutoff holds).
- **Location-eligible attempts** = attempts CFBD marks `locationAnalysisEligible` (excludes spikes, intentional grounding, invalid parses; includes throwaways).  Bucket shares and bucket completion %/YPA use eligible attempts with non-null `airYards` as the denominator, and the method note says so.
- Buckets by `airYards`: < 0 behind the line; 0–9; 10–19; ≥ 20.

## Identity and reconciliation (house match-or-drop discipline)

- Resolve each QB by name + team + season from `/passing/players/season`.  If a name matches ambiguously, drop that QB season and name it in the run log; never guess.
- Cross-check before storing: the CFBD attempts total for the QB's first N games must agree with the report's own ESPN game-log attempts for the same games (data/skill.json / games data) within ±2%.  Document the counting difference you find (spikes and throwaways are the expected cause) in README/AGENTS.  Outside ±2%, drop the QB season and name it in the log.
- External sanity check, reported in your final report: CFBD's full-season aDOT for the current Indiana QBs should land near StatRankings' published figures through 2026-12-13 (Hoover 11.7, Wilson 13.4, team 12.0).  A large disagreement means a mapping or parsing error — investigate before publishing, and say what you found either way.

## Coverage gate

Air yards are parsed from play text, so coverage is partial and varies by season.  Measure it, never assume it:

- A QB season publishes in this section only if, through the equal-games cutoff, **attempts with charted air yards ÷ total attempts ≥ 0.90** (from the per-game rows: sum of `airYardsAttemptsAvailable` ÷ sum of `attempts`).
- Below the gate: omit that QB from the section, log the measured coverage in the run log, and surface a data note on the page (existing notices mechanism) naming the omission and the coverage figure.
- The gate applies per season — 2024 and 2025 coverage must be measured, not assumed from 2026.  If no QB clears the gate, the section does not render at all.
- Never estimate, interpolate, or fill missing air yards.

## Data and refresh behavior

- Store the result in `data/depth.json`, collected by a new collector step in the existing pipeline (follow the collect_natref.py pattern for structure and logging), wired into the same Update report workflow and schedule.  No new workflow.
- Refetch economy, same as the national logs: cache per-game rows; a QB season's stored plays are refetched only when his per-game aggregate line changes.  Prior seasons (2024, 2025) are effectively static once their coverage is established.
- A CFBD outage or auth failure must not fail the rest of the report: the section keeps its last stored data (or stays absent), the failure is named in the run log and in data/last_run.json the way other section failures are, and the deliberate Report problems step treats it like other section failures.  Follow the existing patterns for this.

## Page integration

- template.html gains the section markup; build wiring follows the repo's existing pattern (build_tabs.py / build_report.py produce the data the template renders).  The section renders only when at least one QB clears the gate.
- The cumulative aDOT chart reuses the existing line-chart machinery (chips, underlines, sticky tooltips) — no new chart library, no new visual language.
- The Method section gains a short entry: source (CollegeFootballData passing data), the aDOT and bucket definitions above, and the coverage gate, in the same tone as the existing method notes.
- README.md and AGENTS.md updated: new source, new secret name (never the value), the gate, and the counting-difference note from the reconciliation step.

## Acceptance checks (report each, from real runs)

- Full "Update report" run on the branch completes; data/last_run.json `failed: []` or any failure named and explained as pre-existing.
- For each of the three QB seasons: measured air-yards coverage % and the CFBD-vs-ESPN attempts reconciliation result, stated numerically.
- The built page executed in a DOM harness: all sections populated, 0 script errors, and the Passing depth section present with the QBs that cleared the gate (report the counts and which QBs appear).
- The bucket shares for each published QB sum to 100% (±0.1 rounding) and the chart's final cumulative aDOT equals the section's headline aDOT for the same QB.
- Nothing else on the page changed: diff the built page's other sections' data against main and explain every difference (new-game timing is acceptable if identified as such).
- Branch pushed; main untouched.

## Out of scope for this task

- Direction splits (left/middle/right) — CFBD has them; a later task if Jeff wants them.
- CPOE, PPA, success rate, or any other CFBD advanced metric.
- RB/WR/Team tabs; the ND Report (a matching spec will be written for it separately if Jeff asks).
- Wilson or any other non-comparison QB as a section line — the context line's rank/median is the only place beyond the three comparison QBs.
