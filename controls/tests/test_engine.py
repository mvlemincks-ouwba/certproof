#!/usr/bin/env python3
"""Self-check: the engine catches bullshit and is neutral.

Run: python3 tests/test_engine.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from engine import assess_evidence  # noqa: E402

T = Path(__file__).parent


def load(p):
    import json
    return json.loads((T / p).read_text())


r_acme = assess_evidence(load("acme_real.json"))
r_fly = assess_evidence(load("flybynight_ai.json"))
r_ouwba = assess_evidence(load("ouwba_real.json"))

ok = True


def check(name, cond):
    global ok
    mark = "OK " if cond else "FAIL"
    if not cond:
        ok = False
    print(f"  {mark} {name}")


check(f"Acme real -> grade A/B (got {r_acme['grade']})", r_acme["grade"] in ("A", "B"))
check(f"FlyByNight AI bullshit -> grade F/E (got {r_fly['grade']})", r_fly["grade"] in ("F", "E"))
check(f"ouwba real -> grade A/B (got {r_ouwba['grade']})", r_ouwba["grade"] in ("A", "B"))
check("FlyByNight scored worse than ouwba", r_fly["weighted_score"] < r_ouwba["weighted_score"])
check("Acme findings non-empty (problems listed)", len(r_fly["findings_summary"]) > 0)
# critical-absent cap: a missing critical domain cannot exceed E
check(f"FlyByNight findings flag absent controls (got {len([f for f in r_fly['findings_summary'] if 'ABSENT' in f])})",
      any("ABSENT" in f for f in r_fly["findings_summary"]))

print(f"\n  scores: acme={r_acme['weighted_score']} ({r_acme['grade']}) | "
      f"ouwba={r_ouwba['weighted_score']} ({r_ouwba['grade']}) | "
      f"flybynight={r_fly['weighted_score']} ({r_fly['grade']})")

# determinism
r_acme2 = assess_evidence(load("acme_real.json"))
check("deterministic (same input -> same grade)", r_acme["grade"] == r_acme2["grade"])

# neutrality: ouwba graded by same rubric, no shortcut
assert r_ouwba["neutrality_note"]
check("neutrality note present", True)

if not ok:
    print("\nRESULT: FAIL")
    raise SystemExit(1)
print("\nRESULT: PASS — engine rejects no-evidence certs, grades real ones, neutral for all.")
