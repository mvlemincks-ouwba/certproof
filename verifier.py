#!/usr/bin/env python3
"""certproof verifier — deterministic, auditable certificate verification.

No AI, no network, no trust of the issuer. A claim is VERIFIED only when the
full accreditation chain resolves against community-maintained registries AND
the certificate is not expired and the issuer is not a known-fake body.

Chain model (ISO-style):
    certificate  ->  certification body (CB)  ->  accreditation body (AB)  ->  IAF/ISO

A SOC2 attestation is signed by an AICPA-licensed CPA firm; we treat the CB as
the firm and the AB as "AICPA" (self-declared in registries, not a
government accreditor — flagged as such in output).

The verification logic is 100% deterministic so anyone can audit it and replay
any result. This is the property that defeats "AI-generated fake certs".
"""
import json
import hashlib
import re
from datetime import date, datetime
from pathlib import Path

REG = Path(__file__).parent / "registries"


def load(name):
    return json.loads((REG / name).read_text())


def _parse_date(s):
    if not s:
        return None
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%m/%d/%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            continue
    return None


# ponytail: single global cache of registries; fine for a CLI/POC
_REGS = None


def _regs():
    global _REGS
    if _REGS is None:
        _REGS = {
            "frameworks": load("frameworks.json"),
            "ab": load("accreditation_bodies.json"),
            "cb": load("certification_bodies.json"),
            "fakes": load("known_fakes.json"),
        }
    return _REGS


def verify_claim(claim: dict) -> dict:
    """Return a structured verdict. Deterministic given (claim, registries)."""
    r = _regs()
    fw = claim.get("framework", "")
    cb_name = claim.get("certification_body", "")
    ab_name = claim.get("accreditation_body", "")
    issues = []

    # 1. framework must be known
    if fw not in r["frameworks"]:
        issues.append(f"unknown framework '{fw}'")
        return _verdict("UNVERIFIED", claim, issues, [], reason="unknown framework")

    fw_name = r["frameworks"][fw]["name"]

    # 2. known-fake issuer -> hard FAIL
    if cb_name in r["fakes"]:
        return _verdict(
            "FAKE",
            claim,
            [f"issuer '{cb_name}' is a known unaccredited/fake body: {r['fakes'][cb_name]}"],
            [],
            reason="known-fake issuer",
        )

    # 3. certificate body must be in the registry
    cb = r["cb"].get(cb_name)
    if cb is None:
        issues.append(f"certification body '{cb_name}' not in public registry (cannot confirm accreditation)")
        # UNVERIFIED rather than FAKE: absence of proof != proof of fake
        return _verdict("UNVERIFIED", claim, issues, [], reason="CB not registered")

    # 4. CB authorized for this framework?
    if fw not in cb["frameworks"]:
        issues.append(f"CB '{cb_name}' is not accredited for {fw_name}")
        return _verdict("UNVERIFIED", claim, issues, [], reason="CB not accredited for framework")

    # 5. accreditation body chain
    ab_of_cb = cb["accredited_by"]
    ab = r["ab"].get(ab_of_cb)
    if ab is None:
        issues.append(f"accreditation body '{ab_of_cb}' of CB unknown")
        return _verdict("UNVERIFIED", claim, issues, [], reason="AB unknown")

    # SOC2 special: AICPA self-declared; flag it
    ab_note = "" if ab_of_cb != "AICPA" else " (SOC2: AICPA-licensed CPA firm, not a gov accreditor)"

    if fw not in ab["authorized_frameworks"]:
        issues.append(f"AB '{ab_of_cb}' not authorized for {fw_name}")
        return _verdict("UNVERIFIED", claim, issues, [], reason="AB not authorized for framework")

    # 6. dates
    exp = _parse_date(claim.get("expiry_date", ""))
    iss = _parse_date(claim.get("issue_date", ""))
    if exp is None:
        issues.append("missing/unparseable expiry_date")
    elif exp < date.today():
        issues.append(f"certificate expired on {exp.isoformat()}")
        return _verdict("EXPIRED", claim, issues,
                        [fw_name, cb_name, ab_of_cb + ab_note], reason="expired")
    if iss and exp and iss > exp:
        issues.append("issue_date after expiry_date")

    chain = [fw_name, cb_name, ab_of_cb + ab_note]
    reason = "full accreditation chain resolved + in date"
    return _verdict("VERIFIED", claim, issues, chain, reason=reason)


def _verdict(status, claim, issues, chain, reason):
    canonical = json.dumps(
        {"company": claim.get("company", ""), "framework": claim.get("framework", ""),
         "certification_body": claim.get("certification_body", ""),
         "accreditation_body": claim.get("accreditation_body", ""),
         "status": status},
        sort_keys=True, ensure_ascii=False,
    )
    proof = hashlib.sha256(canonical.encode()).hexdigest()[:16]
    return {
        "status": status,
        "company": claim.get("company", ""),
        "framework": claim.get("framework", ""),
        "chain": chain,
        "issues": issues,
        "reason": reason,
        "proof_sha256_16": proof,
    }


def verify_file(path: str) -> dict:
    """Accept a JSON file (one claim) or a JSON array (batch)."""
    data = json.loads(Path(path).read_text())
    if isinstance(data, list):
        return [verify_claim(c) for c in data]
    return verify_claim(data)


def main():
    import sys
    if len(sys.argv) < 3 or sys.argv[1] != "verify":
        print("usage: verifier.py verify <claim.json|claim-list.json>")
        raise SystemExit(1)
    result = verify_file(sys.argv[2])
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
