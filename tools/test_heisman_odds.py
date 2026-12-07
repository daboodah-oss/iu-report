#!/usr/bin/env python3
"""Offline tests for collect.heisman's BetMGM odds check.  Exit 0 = all pass.

  python3 tools/test_heisman_odds.py

The fixture is BetMGM's Heisman table as published 2026-12-04 (8 players: 6 priced, Malachi Toney "[off the board]",
Keelon Russell blank).  That list must be stored with its 6 prices; an odds cell the scraper cannot read, a list with
fewer than 2 prices, or a player listed twice must still fail the section."""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import collect as C  # noqa: E402

DEC4 = [("Jeremiah Smith (Ohio State)", "-1600", "+1400"), ("Devon Dampier (Utah)", "+750", "+6600"),
        ("Darian Mensah (Miami)", "+6000", "[off the board]"), ("Gio Lopez (Wake Forest)", "+12500", "[off the board]"),
        ("CJ Carr (Notre Dame)", "+25000", "+700"), ("Gunner Stockton (Georgia)", "+25000", "+1500"),
        ("Keelon Russell (Alabama)", "", "+8000"), ("Malachi Toney (Miami)", "[off the board]", "+4000")]

def page(rows):
    body = "".join(f"<tr><td>{p}</td><td>{o}</td><td>{op}</td><td>-</td></tr>" for p, o, op in rows)
    return ('<html><head><meta property="article:modified_time" content="2026-12-04T13:53:22+00:00"></head><body>'
            '<table><thead><tr><th>Player (2026 Team)</th><th>2026 Odds</th><th>Opening Odds</th>'
            f'<th>Last Program Heisman</th></tr></thead><tbody>{body}</tbody></table></body></html>')

class _R:
    def __init__(s, t): s.text = t

stored, fails = [], []
C.U.heisman = lambda s: stored.append(s)
C.U.load = lambda f: {"players": {}, "snapshots": []}
C.espn_player = lambda name: (None, "QB")
C.mark_fresh = lambda name: None

def run(rows):
    del stored[:]; del C.FAILED[:]
    C.get = lambda url, **kw: _R(page(rows))
    C.heisman()
    return stored[0] if stored and not C.FAILED else None

def case(what, cond):
    print(("PASS  " if cond else "FAIL  ") + what)
    if not cond: fails.append(what)

s = run(DEC4)
case("Dec 4 list (6 priced, 1 off the board, 1 blank) is stored", s is not None and len(s["odds"]) == 6)
case("  with the right prices", s is not None and s["odds"].get("Jeremiah Smith") == -1600 and s["odds"].get("Gio Lopez") == 12500)
case("  and no price for Toney or Russell", s is not None and "Malachi Toney" not in s["odds"] and "Keelon Russell" not in s["odds"])
case("an unreadable odds cell fails the section", run(DEC4[:5] + [("Gunner Stockton (Georgia)", "+25,000 (was +3,000)", "+1500")]) is None)
case("text in the odds column fails the section", run(DEC4[:5] + [("Gunner Stockton (Georgia)", "Odds", "+1500")]) is None)
case("only 1 priced player fails the section", run(DEC4[:1] + DEC4[6:]) is None)
case("a player listed twice fails the section", run(DEC4 + DEC4[:1]) is None)
case("odds with no player name fail the section", run(DEC4 + [("", "+5000", "")]) is None)
print(f"\n{'FAIL' if fails else 'OK'}: {len(fails)} failed")
sys.exit(1 if fails else 0)
