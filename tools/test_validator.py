#!/usr/bin/env python3
"""Offline negative tests for update.py's team-season comparison (compare).  Exit 0 = all pass.

  python3 tools/test_validator.py

Each widened tolerance (college-football docs/claude-spec-warnings-model-v2.md Part 1) is tested at its edge: the value just inside
must pass and be printed as a note; the value just outside must be refused; counts that stay exact (games, points)
must be refused at a difference of 1."""
import os, sys
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
import update as U  # noqa: E402

fails = []
def refused(fn):
    try: fn(); return False
    except SystemExit: return True
def case(what, cond):
    print(("PASS  " if cond else "FAIL  ") + what)
    if not cond: fails.append(what)

base = {"games": 12, "pf": 400, "pa": 300, "rush_yds": 2000, "pass_yds": 3000, "total_yds": 5000,
        "third_att": 170, "third_conv": 70, "to_lost": 15, "to_gained": 18}
def cmp(k, delta):
    got = dict(base); got[k] = base[k] + delta
    return lambda: U.compare(got, dict(base), "test")
# yardage: max(5, 0.5%): 2000 -> 10, 3000 -> 15, 5000 -> 25
for k, tol in (("rush_yds", 10), ("pass_yds", 15), ("total_yds", 25)):
    case(f"{k} off by {tol} (0.5%) passes with a note", not refused(cmp(k, tol)) and U.compare({**base, k: base[k] + tol}, dict(base), "t"))
    case(f"{k} off by {tol + 1} is refused", refused(cmp(k, tol + 1)))
small = dict(base, rush_yds=600)
case("small yardage: 5 passes (the floor)", not refused(lambda: U.compare(dict(small, rush_yds=605), dict(small), "t")))
case("small yardage: 6 is refused", refused(lambda: U.compare(dict(small, rush_yds=606), dict(small), "t")))
for k in ("third_att", "third_conv"):
    case(f"{k} off by 5 passes with a note", not refused(cmp(k, 5)) and U.compare({**base, k: base[k] - 5}, dict(base), "t"))
    case(f"{k} off by 6 is refused", refused(cmp(k, 6)))
for k in ("to_lost", "to_gained"):
    case(f"{k} off by 1 passes with a note", U.compare({**base, k: base[k] + 1}, dict(base), "t") != [])
    case(f"{k} off by 2 is refused", refused(cmp(k, 2)))
for k in ("pf", "pa", "games"):
    case(f"{k} off by 1 is refused (exact)", refused(cmp(k, 1)))
print(f"\n{'FAIL' if fails else 'OK'}: {len(fails)} failed")
sys.exit(1 if fails else 0)
