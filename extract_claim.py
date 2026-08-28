#!/usr/bin/env python3
"""Optional claim extractor from a certificate PDF/text.

CRITICAL DESIGN RULE: this module ONLY extracts fields. It NEVER decides
validity. The verifier.py does that. This keeps the AI/parsing layer fully
separable from the trust decision — the whole point of certproof.

For the POC we use regex extraction (no external deps). Swap in a vision/LLM
step later if needed; it must only ever produce a `claim` dict fed to the
verifier, never a verdict.
"""
import json
import re
import sys
from pathlib import Path

FW_MAP = {
    "ISO/IEC 27001": "ISO27001", "ISO 27001": "ISO27001",
    "ISO/IEC 27017": "ISO27017", "ISO 27017": "ISO27017",
    "ISO/IEC 27018": "ISO27018", "ISO 27018": "ISO27018",
    "ISO/IEC 27701": "ISO27701", "ISO 27701": "ISO27701",
    "SOC 2": "SOC2", "SOC2": "SOC2",
    "HDS": "HDS", "Hébergeur": "HDS",
    "PCI DSS": "PCI_DSS",
}

DATE_RE = re.compile(r"(\d{1,2}[/.-]\d{1,2}[/.-]\d{4}|\d{4}[/.-]\d{1,2}[/.-]\d{1,2})")


def extract(text: str, company: str = "") -> dict:
    framework = ""
    for label, code in FW_MAP.items():
        if label.lower() in text.lower():
            framework = code
            break
    dates = DATE_RE.findall(text)
    issue_date = dates[0] if len(dates) > 0 else ""
    expiry_date = dates[-1] if len(dates) > 1 else ""
    return {
        "company": company,
        "framework": framework,
        "certification_body": _first_org(text),
        "accreditation_body": "",
        "issue_date": issue_date,
        "expiry_date": expiry_date,
    }


def _first_org(text):
    # ponytail: naive org guess; good enough for POC extraction, not for verdicts
    m = re.search(r"(SGS|Bureau Veritas|TÜV|BSI|LSTI|AFNOR|Global Trust Certifications)", text)
    return m.group(1) if m else ""


def main():
    if len(sys.argv) < 2:
        print("usage: extract_claim.py <file.txt|file.pdf-as-text> [company]")
        raise SystemExit(1)
    text = Path(sys.argv[1]).read_text(encoding="utf-8", errors="ignore")
    company = sys.argv[2] if len(sys.argv) > 2 else ""
    print(json.dumps(extract(text, company), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
