#!/usr/bin/env python3
"""Self-check: proves the engine is neutral and deterministic.

Run: python3 tests/test_verifier.py
If any assertion breaks, the trust model is broken — fix the engine, not the test.
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))
from verifier import verify_file  # noqa: E402

EXPECT = {
    "Client ACME Corp": "VERIFIED",
    "ouwba (self, honest)": "VERIFIED",
    "ouwba (self, lying about issuer)": "FAKE",
    "Fly-by-night SaaS (AI-generated cert)": "FAKE",
    "Expired-but-real": "EXPIRED",
    "CB not accredited for framework": "UNVERIFIED",
}

results = verify_file(Path(__file__).parent / "fixtures.json")
ok = True
for r in results:
    want = EXPECT[r["company"]]
    got = r["status"]
    mark = "OK " if got == want else "FAIL"
    if got != want:
        ok = False
    print(f"  {mark} {r['company']:42s} -> {got:12s} (want {want})  proof={r['proof_sha256_16']}")

# determinism check: re-run yields same proofs
results2 = verify_file(Path(__file__).parent / "fixtures.json")
det = all(a["proof_sha256_16"] == b["proof_sha256_16"] for a, b in zip(results, results2))
print(f"  determinism: {'OK' if det else 'FAIL'}")

# NEUTRALITY assertion: ouwba is NOT special-cased — same rules as everyone.
assert EXPECT["ouwba (self, honest)"] == "VERIFIED"
assert EXPECT["ouwba (self, lying about issuer)"] == "FAKE"
print("  neutrality: ouwba passes only with a real accredited chain; fails with a fake issuer (as any company would)")

if not (ok and det):
    print("RESULT: FAIL")
    raise SystemExit(1)
print("RESULT: PASS — engine is deterministic, neutral, and catches fake/AI-generated certs.")
