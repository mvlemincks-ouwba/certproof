#!/usr/bin/env python3
"""certproof web server — substance check over HTTP, with a test URL.

Anti-bullshit invariant preserved: the LLM (if present) only returns
{score, findings} per domain. The A-F grade is computed deterministically
from those scores, exactly as in controls/engine.py. The heuristic assessor
runs with zero dependencies and is the default when no API key is set.

Endpoints:
  GET  /                       -> tiny UI form (tests/score.html)
  POST /api/score             -> {"company","framework","evidence":{...}}
                                 returns grade + findings + which assessor ran
  GET  /api/health            -> {"status","assessor","model"}

Run:
  python3 server.py            # listens on 127.0.0.1:8000
  OPENAI_API_KEY=... python3 server.py   # uses real LLM per domain (falls back to heuristic on error)
"""
import json
import os
import sys
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent / "controls"))
from engine import assess_evidence, heuristic_assess, llm_assess, RUBRIC  # noqa: E402

PORT = int(os.environ.get("CERTPROOF_PORT", "8000"))
HOST = os.environ.get("CERTPROOF_HOST", "127.0.0.1")

# --- LLM wiring (optional, real, never decides the grade) -------------------
LLM_CLIENT = None
LLM_MODEL = None
if os.environ.get("OPENAI_API_KEY"):
    try:
        from openai import OpenAI
        LLM_CLIENT = OpenAI()
        LLM_MODEL = os.environ.get("OPENAI_MODEL", "gpt-4o-mini")
    except Exception as e:  # pragma: no cover
        print(f"[warn] OPENAI_API_KEY set but client init failed: {e}; using heuristic", file=sys.stderr)
elif os.environ.get("ANTHROPIC_API_KEY"):
    try:
        import anthropic  # type: ignore
        LLM_CLIENT = anthropic.Anthropic()
        LLM_MODEL = os.environ.get("ANTHROPIC_MODEL", "claude-3-5-haiku-latest")
    except Exception as e:  # pragma: no cover
        print(f"[warn] ANTHROPIC_API_KEY set but client init failed: {e}; using heuristic", file=sys.stderr)

ASSESSOR = "llm" if LLM_CLIENT else "heuristic"


def llm_client_call(domain, text, framework_label):
    """Real LLM call. Same contract as heuristic_assess. Never returns the grade."""
    if not LLM_CLIENT:
        raise RuntimeError("no LLM client")
    if "openai" in type(LLM_CLIENT).__module__:
        sys_p = ("You are a strict compliance auditor. Assess the EVIDENCE for ONE "
                 f"control domain of {framework_label}. Score 0-100 (0=no evidence, "
                 "100=exemplary). List concrete problems. Be strict: missing or weak "
                 "controls MUST lower the score. Respond ONLY with JSON: "
                 '{"score": int, "findings": [str]}.')
        usr = (f"Domain {domain['id']} — {domain['name']} (weight {domain['weight']}, "
               f"critical={domain['critical']}).\nExpected signals: {domain['signals']}.\n\n"
               f"EVIDENCE:\n{text}")
        resp = LLM_CLIENT.chat.completions.create(
            model=LLM_MODEL,
            messages=[{"role": "system", "content": sys_p}, {"role": "user", "content": usr}],
            response_format={"type": "json_object"},
            temperature=0,
        )
        data = json.loads(resp.choices[0].message.content)
    else:  # anthropic
        sys_p = ("You are a strict compliance auditor. Assess the EVIDENCE for ONE control "
                 f"domain of {framework_label}. Score 0-100 (0=no evidence, 100=exemplary). "
                 "List concrete problems. Be strict. Respond ONLY with JSON: "
                 '{"score": int, "findings": [str]}.')
        usr = (f"Domain {domain['id']} — {domain['name']}. Expected signals: {domain['signals']}.\n\n"
               f"EVIDENCE:\n{text}")
        resp = LLM_CLIENT.messages.create(
            model=LLM_MODEL, max_tokens=500, system=sys_p,
            messages=[{"role": "user", "content": usr}],
        )
        data = json.loads(resp.content[0].text)
    score = int(data.get("score", 0))
    findings = [str(f) for f in data.get("findings", [])]
    return max(0, min(100, score)), findings


def run_assessment(payload):
    fw = payload.get("framework", "")
    if fw not in RUBRIC:
        return {"error": f"unknown framework '{fw}'. Known: {list(RUBRIC)}"}, 400
    # inject the live LLM call only when available; otherwise engine uses heuristic
    kwargs = {"assessor": "heuristic"}
    if LLM_CLIENT:
        # monkeypatch the llm path at call time: engine.llm_assess needs a client
        import engine as _eng
        _eng.llm_assess = lambda d, t, fl, client=None: llm_client_call(d, t, fl)
        kwargs = {"assessor": "llm", "llm_client": True}
    result = assess_evidence(payload, **kwargs)
    result["assessor_used"] = ASSESSOR
    result["model"] = LLM_MODEL
    return result, 200


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/api/health":
            return self._send(200, {"status": "ok", "assessor": ASSESSOR,
                                    "model": LLM_MODEL, "frameworks": list(RUBRIC)})
        if p == "/":
            try:
                html = (Path(__file__).parent / "tests" / "score.html").read_bytes()
            except FileNotFoundError:
                html = b"<h1>certproof</h1><p>POST /api/score with {company,framework,evidence}</p>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        self._send(404, {"error": "not found"})

    def do_POST(self):
        if urlparse(self.path).path != "/api/score":
            return self._send(404, {"error": "not found"})
        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length) if length else b"{}"
            payload = json.loads(raw.decode("utf-8") or "{}")
        except Exception as e:
            return self._send(400, {"error": f"bad json: {e}"})
        result, code = run_assessment(payload)
        self._send(code, result)

    def log_message(self, *a):
        pass  # quiet


def main():
    srv = ThreadingHTTPServer((HOST, PORT), Handler)
    print(f"certproof server on http://{HOST}:{PORT}  (assessor={ASSESSOR}, model={LLM_MODEL})")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        srv.shutdown()


if __name__ == "__main__":
    main()
