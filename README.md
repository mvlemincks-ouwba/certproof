# certproof

**Open, transparent verification of third-party security/compliance certifications.**

The problem: AI-driven compliance tools can "generate" a certificate and a
verdict with no real audit trail. Customers then trust a logo, not evidence.
certproof flips the model — it **never trusts the issuer and never lets an AI
decide validity.**

## What it does

Given a *claim* (a JSON describing a certificate: framework, certification
body, accreditation body, dates), certproof resolves the full accreditation
chain against community-maintained, auditable registries:

```
certificate → certification body (CB) → accreditation body (AB) → IAF/ISO
```

A claim is `VERIFIED` only when:
1. the framework is known,
2. the certification body is in the public registry,
3. that CB is accredited *for that framework*,
4. its accreditation body is authorized for it,
5. the certificate is not expired,
6. the issuer is not a known-fake body.

Any break in the chain → `UNVERIFIED`, `EXPIRED`, or `FAKE`.

## Why it's trustworthy

- **Deterministic.** Same input → same output, always. Every verdict carries a
  `proof_sha256_16` hash you can recompute.
- **No AI in the verdict.** Extractions (e.g. from a PDF) only *propose* fields;
  the verifier decides. Swapping the extractor can never change a verdict's
  basis.
- **Neutral by design.** ouwba is just another fixture in the test suite. The
  engine has no special case for any vendor — including the one that authored
  the tool. ouwba is `VERIFIED` **only** with a real accredited chain, and
  `FAKE` if it lies about its issuer, exactly like everyone else.

## Usage

```bash
# verify a single claim (JSON file) or a batch (JSON array)
python3 verifier.py verify tests/fixtures.json

# optional: extract a claim from certificate text (regex, no LLM)
python3 extract_claim.py cert.txt "ACME Corp"

# run the self-check (proves determinism + neutrality)
python3 tests/test_verifier.py
```

Claim schema:
```json
{
  "company": "ACME Corp",
  "framework": "ISO27001",
  "certification_body": "SGS",
  "accreditation_body": "COFRAC",
  "issue_date": "2024-01-15",
  "expiry_date": "2027-01-14"
}
```

## Registries (community-maintained)

`registries/` holds JSON that anyone can extend via pull request:
- `frameworks.json` — recognized frameworks
- `accreditation_bodies.json` — national accreditors (COFRAC, UKAS, DAkkS…)
- `certification_bodies.json` — known CBs and their accreditation
- `known_fakes.json` — issuers that sell fake/instant certificates
- `hds_hosts.json` — authoritative HDS host list (contribute from ans.gouv.fr)

**Important:** the default registries are illustrative. The authority of a
verdict comes from *your* registries. For production, pin to vetted sources
(official accreditation body lists, ANS HDS register). The tool stays neutral:
it verifies against whatever registries you trust.

## License

MIT — see LICENSE.
