# certproof

**Open, transparent verification of third-party security/compliance certifications.**

Two independent layers, both designed to defeat "AI-generated cert" bullshit:

## 1. Chain verification (`verifier.py`)
Resolves the accreditation chain (certificate → certification body →
accreditation body → IAF/ISO) against community registries. Catches fake
issuers. See original README section.

## 2. Substance verification (`controls/engine.py`)  ← the real differentiator
A company A wants to know if company B's certification is *real* — i.e. whether
B actually operates the controls the label implies: risk analysis, policies,
procedures, evidence, KPIs. The engine scores B's **evidence** against a
PUBLIC, auditable rubric and produces:

- a **letter grade A–F** (deterministic), and
- a **list of concrete problems** per control domain.

### Anti-bullshit design (the whole point)
- **The AI never outputs the grade.** It only assesses each control domain
  against the published rubric and returns a 0–100 score + findings. The letter
  grade is computed **deterministically** from those scores. Swapping the
  assessor cannot change the basis of a grade.
- **No evidence = fail.** Any control domain with no submitted evidence scores
  0. A missing *critical* domain caps the grade at E.
- **Public rubric.** `controls/rubric.json` is the scoring contract — anyone can
  audit exactly WHY a company got a C. Community-maintainable via PR.
- **Neutral by construction.** ouwba — the author of this tool — is scored by
  the exact same rubric, with no special case. See `controls/tests/ouwba_real.json`
  in the self-check: it gets a B only because the evidence earns it, and would
  get an F if it submitted nothing.

### Two assessors, same contract
- `heuristic_assess` — offline baseline (signal detection). Runs with zero
  dependencies; fully transparent and explainable.
- `llm_assess` — **drop-in production path**: deeper judgment via an LLM,
  identical contract (`{score, findings}` per domain, never the grade). Stubbed
  so the repo stays runnable + testable offline. Wiring a real client is ~10
  lines (prompt included in the docstring).

### Usage
```bash
# Score a company's evidence submission against a framework
python3 controls/engine.py assess controls/tests/acme_real.json

# Self-check: real dossiers pass, AI-bullshit fails, ouwba neutral
python3 controls/tests/test_engine.py
```

Evidence file schema:
```json
{
  "company": "B",
  "framework": "ISO27001",
  "evidence": {
    "A.5.1": "<policy text>",
    "A.5.8": "<risk register text>",
    "...":   "<domain evidence text>"
  }
}
```
Domains and weights live in `controls/rubric.json` (ISO 27001, SOC 2, HDS
covered; add frameworks by editing the rubric — no code change needed).

## Why it lets you out-compete lazy competitors
Competitors that "AI-generate" a verdict give you a logo and a score with no
audit trail. certproof gives a **reproducible, rubric-backed grade + the
specific gaps found**. A company scoring F is demonstrably not ISO 27001 in
substance, regardless of the certificate on their wall.

## License
MIT.
