#!/usr/bin/env python3
"""Passing depth (air yards) for the QB tab's comparison quarterbacks.  Called from collect.py (no AI step).

Source: CollegeFootballData (CFBD) passing API, Bearer auth with the CFBD_API_KEY secret (env var; never logged).
  /passing/players/season ... each roster QB's CFBD playerId for his season (name + team + season; ambiguous = dropped),
                              plus the current season's all-FBS rows for the context line (median aDOT, rank)
  /passing/players/games .... per-game rows: attempts, air-yard coverage, total air yards (the aDOT and the gate)
  /passing/plays ............ per-attempt rows (airYards, outcome, totalYards, locationAnalysisEligible): the depth buckets
  /games .................... gameId -> date, to line CFBD games up with the report's own game order (data/games.json)

Checks before anything is stored (house match-or-drop): the QB resolves to exactly one CFBD player; his per-attempt
rows agree with his per-game rows game by game (attempts, attempts with air yards, total air yards); and his CFBD
attempts over the report's first N games agree with the report's ESPN attempts for the same games within 2%.  A QB
season that fails is dropped and named in the run log, never estimated.  The 90% coverage gate is measured here and
logged, and applied again by build_tabs.depth (N moves every week, so the build decides what publishes).
Refetch economy: a QB season's plays are refetched only when his per-game line changes; a completed season that is
stored is not refetched at all.
"""
import datetime as dt, os, re, statistics, time
from urllib.parse import urlencode
from zoneinfo import ZoneInfo

import requests

API = "https://api.collegefootballdata.com"
TEAM = "Indiana"
TOL, GATE = 0.02, 0.90
BUCKETS = [("behind", None, -1), ("short", 0, 9), ("mid", 10, 19), ("deep", 20, None)]  # air yards: <0, 0-9, 10-19, 20+


class Mismatch(ValueError): pass


def norm(name):
    s = re.sub(r"[.,'’]", "", str(name).lower())
    s = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", s)
    return re.sub(r"\s+", " ", s).strip()


def bucket(ay):
    for key, lo, hi in BUCKETS:
        if (lo is None or ay >= lo) and (hi is None or ay <= hi): return key


def cfbd(C, path, **params):
    url = f"{API}{path}?{urlencode(params)}"
    if os.environ.get("OFFLINE_RAW"): return C.get(url).json()
    key = os.environ.get("CFBD_API_KEY", "").strip()
    if not key: raise ValueError("CFBD_API_KEY is not set (Actions secret); passing depth not collected")
    r = requests.get(url, headers={**C.UA, "Authorization": f"Bearer {key}", "Accept": "application/json"}, timeout=60)
    if r.status_code in (401, 403): raise ValueError(f"CFBD refused the CFBD_API_KEY secret (HTTP {r.status_code}) for {path}")
    if os.environ.get("SAVE_RAW"):
        d = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw"); os.makedirs(d, exist_ok=True)
        open(os.path.join(d, re.sub(r"[^A-Za-z0-9]+", "_", url)[-120:] + ".txt"), "w").write(f"{r.status_code}\n{r.text}")
    r.raise_for_status()
    time.sleep(0.3)
    return r.json()


def et_date(iso):
    return dt.datetime.fromisoformat(iso.replace("Z", "+00:00")).astimezone(ZoneInfo("America/Indiana/Indianapolis")).date().isoformat()


def game_dates(C, season):
    """{gameId: Eastern date} for every Indiana game CFBD lists in `season` (regular season and postseason)."""
    return {g["id"]: et_date(g["startDate"]) for g in cfbd(C, "/games", year=season, team=TEAM, seasonType="both")}


def line_sig(rows):
    return [[r["gameId"], r["attempts"], r["completions"], r["airYardsAttemptsAvailable"], r["totalAirYards"]] for r in rows]


def plays_by_game(C, season, pid, games):
    """Per-game bucket aggregates from the QB's attempts, checked game by game against his per-game rows."""
    plays = cfbd(C, "/passing/plays", year=season, team=TEAM, passerId=pid, seasonType="both")
    plays = [p for p in plays if str(p.get("passerId")) == str(pid)]
    out = {}
    for g in games:
        ps = [p for p in plays if p["gameId"] == g["gameId"]]
        ay = [p for p in ps if p.get("airYards") is not None]
        got = (len(ps), len(ay), sum(p["airYards"] for p in ay))
        want = (g["attempts"], g["airYardsAttemptsAvailable"], g["totalAirYards"] or 0)
        if got != want:
            raise Mismatch(f"game {g['gameId']} ({g['date']} {g['opponent']}): plays give attempts/charted/air yards {got}, per-game row {want}")
        b = {k: {"att": 0, "cmp": 0, "yds": 0, "yds_missing": 0} for k, _, _ in BUCKETS}
        for p in ay:
            if not p.get("locationAnalysisEligible"): continue
            x = b[bucket(p["airYards"])]; x["att"] += 1
            if p.get("outcome") == "completion":
                x["cmp"] += 1
                if p.get("totalYards") is None: x["yds_missing"] += 1
                else: x["yds"] += p["totalYards"]
        out[g["gameId"]] = {"buckets": b, "eligible": sum(1 for p in ps if p.get("locationAnalysisEligible")),
                            "eligible_no_air": sum(1 for p in ps if p.get("locationAnalysisEligible") and p.get("airYards") is None),
                            "spikes": sum(1 for p in ps if p.get("isSpike")), "throwaways": sum(1 for p in ps if p.get("isThrowaway"))}
    return out


def reconcile(blk, espn_games, n):
    """CFBD attempts over the report's first N games (data/games.json order) vs the report's ESPN attempts: within 2% or Mismatch."""
    first = espn_games[:n]
    by_date = {g["date"]: g for g in blk["games"]}
    cf_att = sum(by_date[g["date"]]["attempts"] for g in first if g["date"] in by_date)
    es_att = sum(g["att"] for g in first)
    missing = [f"{g['date']} {g['opp']} ({g['att']} att)" for g in first if g["date"] not in by_date]
    extra = [f"{g['date']} {g['opponent']}" for g in blk["games"] if g["date"] not in {x["date"] for x in espn_games}]
    diff = (cf_att - es_att) / es_att if es_att else 1.0
    rec = {"games": len(first), "cfbd_att": cf_att, "espn_att": es_att, "diff_pct": round(100 * diff, 2), "cfbd_missing_games": missing, "cfbd_extra_games": extra}
    if abs(diff) > TOL:
        raise Mismatch(f"CFBD attempts {cf_att} vs ESPN {es_att} over his first {len(first)} games ({100 * diff:+.1f}%, limit {100 * TOL:.0f}%)"
                       + (f"; CFBD has no row for {', '.join(missing)}" if missing else ""))
    return rec


def qb_season(C, q, stored):
    """Fetch one roster QB's season from CFBD (or reuse it), or raise Mismatch (dropped, named in the log)."""
    season = q["season"]
    if stored and season < C.SEASON and stored.get("games") and stored.get("player_id"):
        return stored, "stored (completed season, not refetched)"
    allrows = cfbd(C, "/passing/players/season", year=season, team=TEAM, seasonType="both")
    rows = [r for r in allrows if norm(r["player"]) == norm(q["name"])]
    if not allrows:
        fbs = len(cfbd(C, "/passing/players/season", year=season, seasonType="both"))
        raise Mismatch(f"CollegeFootballData lists no {TEAM} passers for {season} ({fbs} FBS passers in all that season)")
    if len(rows) != 1:
        seen = ", ".join(f"{r['player']} ({r['attempts']} att)" for r in allrows)
        raise Mismatch(f"{len(rows)} CollegeFootballData passers named {q['name']} on {TEAM} {season}; need exactly one (it lists: {seen})")
    pid, srow = str(rows[0]["playerId"]), rows[0]
    dates = game_dates(C, season)
    games = []
    for r in cfbd(C, "/passing/players/games", year=season, team=TEAM, passerId=pid, seasonType="both"):
        if str(r["playerId"]) != pid: continue
        if r["gameId"] not in dates: raise Mismatch(f"CFBD game {r['gameId']} vs {r['opponent']} is not on CFBD's {TEAM} {season} schedule")
        games.append({"gameId": r["gameId"], "date": dates[r["gameId"]], "week": r["week"], "seasonType": r["seasonType"], "opponent": r["opponent"],
                      **{k: r[k] for k in ("attempts", "completions", "airYardsAttemptsAvailable", "totalAirYards", "locationEligibleAttempts")}})
    games.sort(key=lambda g: g["date"])
    if len({g["date"] for g in games}) != len(games): raise Mismatch("two CFBD games on one date")
    sig = line_sig(games)
    if stored and stored.get("player_id") == pid and stored.get("line_sig") == sig:
        bg, how = {g["gameId"]: {k: g[k] for k in ("buckets", "eligible", "eligible_no_air", "spikes", "throwaways")} for g in stored["games"]}, "plays reused (per-game line unchanged)"
    else:
        bg, how = plays_by_game(C, season, pid, games), "plays fetched"
    for g in games: g.update(bg[g["gameId"]])
    return {"key": q["key"], "name": q["name"], "season": season, "player_id": pid, "cfbd_name": srow["player"], "line_sig": sig, "games": games,
            "season_line": {k: srow[k] for k in ("attempts", "airYardsAttemptsAvailable", "totalAirYards", "averageDepthOfTarget")}}, how


def context(C, season):
    """FBS median aDOT and ranks for the current season: passers with at least 15 attempts per team game (the NCAA
    passing minimum).  Attempts-only qualification (Jeff's ruling, 2026-12-19): no charting-coverage requirement;
    a passer still needs at least one charted attempt to have an aDOT at all."""
    gp = {}
    for g in cfbd(C, "/games", year=season, seasonType="both"):
        if not g.get("completed"): continue
        for side in ("home", "away"): gp[g[f"{side}Team"]] = gp.get(g[f"{side}Team"], 0) + 1
    through = max((et_date(g["startDate"]) for g in cfbd(C, "/games", year=season, team=TEAM, seasonType="both") if g.get("completed")), default=None)
    rows = []
    for r in cfbd(C, "/passing/players/season", year=season, seasonType="both"):
        tg = gp.get(r["team"], 0)
        if not tg or r["attempts"] < 15 * tg or not r["attempts"] or not r["airYardsAttemptsAvailable"]: continue
        rows.append({"player": r["player"], "playerId": str(r["playerId"]), "team": r["team"], "adot": r["totalAirYards"] / r["airYardsAttemptsAvailable"]})
    if len(rows) < 20: raise Mismatch(f"only {len(rows)} qualified FBS passers")
    rows.sort(key=lambda r: -r["adot"])
    return {"season": season, "through": through, "qualified": len(rows), "median_adot": statistics.median(r["adot"] for r in rows),
            "rule": "FBS passers with at least 15 attempts per team game",
            "adots": {r["playerId"]: r["adot"] for r in rows}}


def sanity(C, season):
    """Full-season CFBD aDOT for every Indiana passer and the team, for the run log (compared by hand to published figures)."""
    out = {r["player"]: r["averageDepthOfTarget"] for r in cfbd(C, "/passing/players/season", year=season, team=TEAM, seasonType="both") if r["attempts"]}
    t = cfbd(C, "/passing/teams/season", year=season, team=TEAM, seasonType="both")
    off = (t[0].get("offense") or {}) if t else {}
    if off.get("airYardsAttemptsAvailable"): out["team"] = off["totalAirYards"] / off["airYardsAttemptsAvailable"]
    return out


def run(C, U):
    def job():
        d = U.load_or("depth.json", {})
        g = U.load("games.json")
        roster = sorted(U.roster()["qbs"], key=lambda q: -q["season"])
        n = len(g.get(roster[0]["key"], {}).get("games", []))
        qbs, dropped = {}, []
        for q in roster:
            espn = g.get(q["key"], {}).get("games", [])
            if not espn: dropped.append({"key": q["key"], "season": q["season"], "reason": "no stored ESPN game log"}); continue
            try:
                blk, how = qb_season(C, q, (d.get("qbs") or {}).get(q["key"]))
                blk["reconcile"] = reconcile(blk, espn, n)
            except Mismatch as e:
                dropped.append({"key": q["key"], "season": q["season"], "reason": str(e)}); C.log(f"[depth] {q['short']} {q['season']}: DROPPED: {e}"); continue
            first = {x["date"] for x in espn[:n]}
            gs = [x for x in blk["games"] if x["date"] in first]
            att, cov = sum(x["attempts"] for x in gs), sum(x["airYardsAttemptsAvailable"] for x in gs)
            r = blk["reconcile"]
            C.log(f"[depth] {q['short']} {q['season']}: CFBD {blk['cfbd_name']} ({blk['player_id']}); {how}; first {len(espn[:n])} games: "
                  f"air-yards coverage {cov}/{att} = {100 * cov / att:.1f}% ({'clears' if att and cov / att >= GATE else 'below'} the 90% gate); "
                  f"attempts CFBD {r['cfbd_att']} vs ESPN {r['espn_att']} ({r['diff_pct']:+.2f}%)"
                  + (f"; CFBD games not in the report: {', '.join(r['cfbd_extra_games'])}" if r["cfbd_extra_games"] else ""))
            qbs[q["key"]] = blk
        if not qbs: raise ValueError("no QB season could be verified: " + "; ".join(f"{x['key']} {x['season']}: {x['reason']}" for x in dropped))
        ctx = None
        try: ctx = context(C, C.SEASON)
        except Mismatch as e: C.log(f"[depth] context line not computed: {e}")
        try:
            s = sanity(C, C.SEASON)
            C.log("[depth] CFBD full-season aDOT, Indiana " + str(C.SEASON) + ": " + ", ".join(f"{k} {v:.1f}" for k, v in s.items() if v is not None))
        except Exception as e: C.log(f"[depth] sanity figures not available: {e}")
        U.depth({"season": C.SEASON, "n": n, "qbs": qbs, "dropped": dropped, "context": ctx})
    C.section("depth")(job)()
