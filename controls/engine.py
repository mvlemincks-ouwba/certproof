#!/usr/bin/env python3
"""certproof controls engine — substance check behind a certification.

COMPANY A wants to know if COMPANY B's certification is real, i.e. whether B
actually operates the controls the label implies (risk analysis, policies,
procedures, evidence, KPIs). This module scores B's *evidence* against a
PUBLIC, auditable rubric and produces a letter grade A-F plus the problems found.

ANTI-BULLSHIT DESIGN (the whole point):
  * The AI never outputs the grade. It only assesses each control domain
    against the published rubric and returns a 0-100 score + findings.
  * The letter grade is computed DETERMINISTICALLY from those scores.
  * The rubric is public + community-maintainable, so anyone can audit WHY a
    company got a C. No black box, no vendor favoritism.
  * ouwba (or any author of this tool) is scored by the exact same rubric.

Two assessors are provided:
  * heuristic_assess  — offline baseline (signal detection). Runs with no API.
  * llm_assess        — DROP-IN production path. Same contract, deeper judgment.
                        Stubbed here (raises unless a client is injected) so the
                        repo stays runnable + testable offline and never fakes a
                        model call.

Evidence contract (company B's submission):
  {"company": "B", "framework": "ISO27001",
   "evidence": {"A.5.1": "<policy text>", "A.5.8": "<risk register text>", ...}}
Domains absent from `evidence` => score 0 (NO EVIDENCE = FAIL). This is the
rule that defeats "AI-generated cert with no real controls".
"""
import json
import re
from datetime import datetime, timezone
from pathlib import Path

RUBRIC = json.loads((Path(__file__).parent / "rubric.json").read_text())

GRADE_THRESH = [("A", 90), ("B", 80), ("C", 70), ("D", 60), ("E", 50)]  # F < 50
RANK = {"A": 6, "B": 5, "C": 4, "D": 3, "E": 2, "F": 1}


# ---------------------------------------------------------------------------
# Assessors — same contract: (domain:dict, text:str) -> (score:int, findings:list)
# ---------------------------------------------------------------------------
def heuristic_assess(domain: dict, text: str):
    """Offline baseline. Detects expected control signals + maturity markers.
    Transparent and explainable; replace with llm_assess in production."""
    if not text or not text.strip():
        return 0, [f"Aucune preuve fournie pour {domain['id']} — {domain['name']}"]
    t = text.lower()
    score = 55  # evidence present already credible; absent domain stays at 0 via caller
    findings = []
    for sig in domain["signals"]:
        if sig.lower() in t:
            score += 9
        else:
            findings.append(f"Signal attendu manquant (« {sig} ») — {domain['id']}")
    # maturity markers
    if re.search(r"\d{4}", t) and any(w in t for w in ["révision", "review", "mise à jour", "mise a jour", "révisée", "révisé"]):
        score += 10
    else:
        findings.append(f"Pas de preuve de révision/mise à jour périodique — {domain['id']}")
    if any(w in t for w in ["responsable", "owner", "rssi", "dpd", "rôles définis", "comité"]):
        score += 5
    else:
        findings.append(f"Aucun responsable identifié — {domain['id']}")
    score = min(100, score)
    if score < 50:
        findings.append(f"Preuve insuffisante pour valider {domain['id']} ({score}/100)")
    return score, findings


def llm_assess(domain: dict, text: str, framework_label: str, client=None):
    """PRODUCTION PATH (stub). Inject `client` (OpenAI/Anthropic/etc.).
    The model MUST return per-domain {score, findings} — never the grade.
    System prompt + JSON schema below; dropping in a real call is ~10 lines.

    system = (
      "You are a compliance auditor. Assess the evidence for ONE control "
      f"domain of {framework_label}. Score 0-100 (0=no evidence, 100=exemplary) "
      "and list concrete problems. Be strict: missing/weak controls must lower "
      "the score. Return ONLY JSON: {\"score\": int, \"findings\": [str]}."
    )
    user = f"Domain {domain['id']} — {domain['name']}.\nExpected signals: "
           f"{domain['signals']}.\n\nEVIDENCE:\n{text}"
    # response = client.chat.completions.create(model=..., response_format=json, ...)
    # return response.score, response.findings
    """
    if client is None:
        raise NotImplementedError(
            "llm_assess needs a client (OpenAI/Anthropic/...). "
            "Use heuristic_assess for offline runs, or inject a client."
        )
    # ponytail: real call lives here in production; identical contract to heuristic
    raise NotImplementedError("wire your LLM client call here")


# ---------------------------------------------------------------------------
# Aggregation (deterministic) — this is what makes the grade trustworthy
# ---------------------------------------------------------------------------
def _letter(score: float) -> str:
    for letter, thr in GRADE_THRESH:
        if score >= thr:
            return letter
    return "F"


def assess_evidence(evidence_json: dict, assessor="heuristic", llm_client=None) -> dict:
    fw = evidence_json["framework"]
    if fw not in RUBRIC:
        raise ValueError(f"unknown framework '{fw}'. Known: {list(RUBRIC)}")
    domains = RUBRIC[fw]["domains"]
    evidence = evidence_json.get("evidence", {})
    fn = heuristic_assess if assessor == "heuristic" else \
        (lambda d, t: llm_assess(d, t, RUBRIC[fw]["label"], llm_client))

    results = []
    for d in domains:
        text = evidence.get(d["id"], "")
        score, findings = fn(d, text)
        results.append({
            "id": d["id"], "name": d["name"], "weight": d["weight"],
            "critical": d["critical"], "score": score, "findings": findings,
        })

    total_w = sum(d["weight"] for d in domains)
    weighted = sum(r["score"] * r["weight"] for r in results) / total_w

    grade = _letter(weighted)
    # anti-bullshit cap: a critical domain with NO evidence can't score above E
    if any(r["critical"] and r["score"] == 0 for r in results) and RANK[grade] > RANK["E"]:
        grade = "E"

    findings_summary = []
    for r in sorted(results, key=lambda x: -x["weight"]):
        if r["score"] == 0:
            findings_summary.append(f"[ABSENT] {r['id']} {r['name']} — aucune preuve")
        for f in r["findings"]:
            findings_summary.append(f"[{r['id']}] {f}")

    return {
        "company": evidence_json.get("company", ""),
        "framework": fw,
        "framework_label": RUBRIC[fw]["label"],
        "grade": grade,
        "weighted_score": round(weighted, 1),
        "assessor": assessor,
        "domains": results,
        "findings_summary": findings_summary,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "neutrality_note": "Grade computed deterministically from per-domain scores; "
                           "same rubric for every company including the tool's author.",
    }


def main():
    import sys
    if len(sys.argv) < 3 or sys.argv[1] != "assess":
        print("usage: engine.py assess <evidence.json> [--framework ISO27001] [--assessor heuristic]")
        raise SystemExit(1)
    path = sys.argv[2]
    assessor = "heuristic"
    for i, a in enumerate(sys.argv):
        if a == "--assessor" and i + 1 < len(sys.argv):
            assessor = sys.argv[i + 1]
    ev = json.loads(Path(path).read_text())
    out = assess_evidence(ev, assessor=assessor)
    print(json.dumps(out, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
