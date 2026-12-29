"""Realistic Banking / NBFC / Insurance Underwriting POC web server.

Serves app/index.html and proxies underwriting requests to either:
  - Amazon Bedrock AgentCore Runtime (boto3 bedrock-agentcore)
  - kagent / local Docker A2A endpoint (JSON-RPC message/send)
Also records Human-in-the-Loop (HITL) reviewer sign-offs to app/hitl_audit.jsonl.
"""

import argparse
import http.server
import json
import math
import os
import pathlib
import re
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid

ROOT = pathlib.Path(__file__).parent
AUDIT_FILE = ROOT / "hitl_audit.jsonl"
APPLICANT_RE = re.compile(r"^[A-Za-z0-9-]{1,40}$")


def parse_positive_amount(value) -> float:
    if isinstance(value, bool):
        raise ValueError("loan_amount must be a positive number")
    amount = float(value)
    if not (0 < amount < math.inf):
        raise ValueError("loan_amount must be greater than 0")
    return amount


def invoke_agentcore(arn: str, region: str, applicant_id: str, loan_amount: float, session_id: str) -> dict:
    import boto3

    client = boto3.client("bedrock-agentcore", region_name=region)
    payload = json.dumps({"applicant_id": applicant_id, "loan_amount": loan_amount}).encode()
    response = client.invoke_agent_runtime(
        agentRuntimeArn=arn,
        runtimeSessionId=session_id,
        payload=payload,
    )
    raw = response["response"].read().decode()
    return json.loads(raw)


def extract_a2a_text(result: dict) -> str:
    parts = []
    for artifact in result.get("artifacts", []):
        for p in artifact.get("parts", []):
            if "text" in p:
                parts.append(p["text"])
    if not parts and "status" in result:
        msg = result["status"].get("message", {})
        for p in msg.get("parts", []):
            if "text" in p:
                parts.append(p["text"])
    if not parts and "parts" in result:
        for p in result["parts"]:
            if "text" in p:
                parts.append(p["text"])
    return "\n".join(parts).strip() or json.dumps(result)


def invoke_a2a(url: str, prompt_text: str, session_id: str) -> dict:
    message = {
        "role": "user",
        "messageId": str(uuid.uuid4()),
        "contextId": session_id,
        "parts": [{"kind": "text", "text": prompt_text}],
    }
    body = {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": "message/send", "params": {"message": message}}
    req = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        reply = json.load(resp)
    if "error" in reply:
        raise RuntimeError(reply["error"].get("message", str(reply["error"])))
    text = extract_a2a_text(reply.get("result", {}))
    return {"recommendation": text, "evidence": []}


def summarize_outcome(data: dict) -> dict:
    """Extract decision, credit score, risk tier, and HITL flag from evidence or text."""
    recommendation = str(data.get("recommendation", ""))
    evidence = data.get("evidence", [])
    score = None
    tier = None
    decision = None
    rule = None
    tool_error = False

    for item in evidence:
        if item.get("status") == "error":
            tool_error = True
        try:
            parsed = json.loads(item.get("result", ""))
        except (TypeError, ValueError):
            continue
        if isinstance(parsed, dict):
            if "credit_score" in parsed:
                score = parsed["credit_score"]
            if "risk_tier" in parsed:
                tier = parsed["risk_tier"]
            if "decision" in parsed:
                decision = parsed["decision"]
            if "rule" in parsed:
                rule = parsed["rule"]

    upper = recommendation.upper()
    if not decision:
        if tool_error or "MANUAL REVIEW" in upper or "CANNOT BE DECIDED" in upper:
            decision = "MANUAL_REVIEW"
        elif "REFER" in upper:
            decision = "REFER"
        elif "DECLINE" in upper:
            decision = "DECLINE"
        elif "APPROVE" in upper:
            decision = "APPROVE"
        else:
            decision = "REFER"

    hitl_required = tool_error or decision in ("REFER", "MANUAL_REVIEW")
    return {
        "decision": decision,
        "credit_score": score,
        "risk_tier": tier,
        "rule": rule,
        "tool_error": tool_error,
        "hitl_required": hitl_required,
    }


def credit_policy_profile(score: int) -> dict:
    """Return industry risk band and automated approval cap matching rating rules."""
    if score >= 720:
        return {"risk_tier": "LOW", "band": "Prime (720–850)", "auto_limit": 100000}
    if score >= 650:
        return {"risk_tier": "MEDIUM", "band": "Near-Prime (650–719)", "auto_limit": 25000}
    return {"risk_tier": "HIGH", "band": "Sub-Prime (< 650)", "auto_limit": 0}


def fetch_bureau_score(applicant_id: str, region: str) -> dict:
    """Query the live underwriting-bureau service for pre-submission credit intelligence."""
    import boto3

    fn_name = os.getenv("BUREAU_FUNCTION", "underwriting-bureau")
    resp = boto3.client("lambda", region_name=region).invoke(
        FunctionName=fn_name,
        Payload=json.dumps({"applicant_id": applicant_id}).encode(),
    )
    body = json.loads(resp["Payload"].read())
    if "FunctionError" in resp or "error" in body:
        msg = body.get("errorMessage") or body.get("error") or "Credit bureau service unavailable"
        return {"available": False, "applicant_id": applicant_id, "error": msg}
    score = int(body["credit_score"])
    return {"available": True, "applicant_id": applicant_id, "credit_score": score, **credit_policy_profile(score)}


class UnderwritingHandler(http.server.BaseHTTPRequestHandler):
    default_arn = ""
    default_a2a_url = ""
    default_region = "us-east-1"

    def log_message(self, fmt, *args):
        print(f"[poc-ui] {self.address_string()} - {fmt % args}")

    def send_json(self, status: int, payload: dict) -> None:
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/" or parsed.path == "/index.html":
            html = (ROOT / "index.html").read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(html)))
            self.end_headers()
            self.wfile.write(html)
            return
        if parsed.path == "/api/config":
            self.send_json(
                200,
                {
                    "agentcore_arn": self.default_arn,
                    "a2a_url": self.default_a2a_url,
                    "region": self.default_region,
                },
            )
            return
        if parsed.path == "/api/credit-score":
            qs = urllib.parse.parse_qs(parsed.query)
            applicant_id = str((qs.get("applicant_id") or [""])[0]).strip()
            if not APPLICANT_RE.fullmatch(applicant_id):
                self.send_json(400, {"available": False, "error": "Invalid applicant_id format"})
                return
            try:
                info = fetch_bureau_score(applicant_id, self.default_region)
            except Exception as err:
                info = {"available": False, "applicant_id": applicant_id, "error": str(err)}
            self.send_json(200, info)
            return
        self.send_json(404, {"error": "Not found"})

    def do_POST(self):
        length = int(self.headers.get("Content-Length", "0"))
        try:
            body = json.loads(self.rfile.read(length).decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            self.send_json(400, {"error": "Invalid JSON body"})
            return

        if self.path == "/api/underwrite":
            self.handle_underwrite(body)
            return
        if self.path == "/api/hitl-decision":
            self.handle_hitl(body)
            return
        self.send_json(404, {"error": "Not found"})

    def handle_underwrite(self, body: dict) -> None:
        applicant_id = str(body.get("applicant_id", "")).strip()
        if not APPLICANT_RE.fullmatch(applicant_id):
            self.send_json(400, {"error": "applicant_id must match [A-Za-z0-9-]{1,40}"})
            return
        try:
            loan_amount = parse_positive_amount(body.get("loan_amount"))
        except (TypeError, ValueError) as err:
            self.send_json(400, {"error": str(err)})
            return

        runtime = body.get("runtime", "agentcore")
        domain = str(body.get("domain", "Banking"))
        purpose = str(body.get("purpose", "")).strip()
        region = str(body.get("region", self.default_region)).strip() or "us-east-1"
        session_id = str(uuid.uuid4())
        started = time.time()

        try:
            if runtime == "agentcore":
                arn = str(body.get("target") or self.default_arn).strip()
                if not arn:
                    self.send_json(400, {"error": "AgentCore Runtime ARN is required"})
                    return
                result = invoke_agentcore(arn, region, applicant_id, loan_amount, session_id)
            elif runtime == "a2a":
                url = str(body.get("target") or self.default_a2a_url).strip()
                if not url:
                    self.send_json(400, {"error": "A2A Endpoint URL is required"})
                    return
                custom_prompt = str(body.get("prompt", "")).strip()
                prompt_text = custom_prompt or (
                    f"[{domain}] Underwrite applicant {applicant_id} requesting ${loan_amount:,.2f}"
                    + (f" for {purpose}." if purpose else ".")
                    + " Return the credit score, risk tier, decision, and rule. If a tool fails, recommend manual review."
                )
                result = invoke_a2a(url, prompt_text, session_id)
            else:
                self.send_json(400, {"error": "runtime must be 'agentcore' or 'a2a'"})
                return
        except Exception as err:
            self.send_json(502, {"error": str(err), "session_id": session_id})
            return

        if "error" in result:
            self.send_json(400, {"error": result["error"], "session_id": session_id})
            return

        elapsed_ms = round((time.time() - started) * 1000)
        summary = summarize_outcome(result)
        self.send_json(
            200,
            {
                "session_id": session_id,
                "runtime": runtime,
                "domain": domain,
                "applicant_id": applicant_id,
                "loan_amount": loan_amount,
                "purpose": purpose,
                "elapsed_ms": elapsed_ms,
                "recommendation": result.get("recommendation", ""),
                "evidence": result.get("evidence", []),
                "summary": summary,
            },
        )

    def handle_hitl(self, body: dict) -> None:
        reviewer = str(body.get("reviewer", "")).strip()
        human_decision = str(body.get("human_decision", "")).strip()
        notes = str(body.get("notes", "")).strip()
        if not reviewer or not human_decision:
            self.send_json(400, {"error": "reviewer and human_decision are required"})
            return

        record = {
            "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "session_id": str(body.get("session_id", "")),
            "domain": str(body.get("domain", "")),
            "applicant_id": str(body.get("applicant_id", "")),
            "loan_amount": body.get("loan_amount"),
            "ai_decision": str(body.get("ai_decision", "")),
            "human_decision": human_decision,
            "reviewer": reviewer,
            "notes": notes,
        }
        with AUDIT_FILE.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(record) + "\n")
        self.send_json(200, {"saved": True, "record": record})


def main():
    parser = argparse.ArgumentParser(description="Underwriting Omni POC Web App")
    parser.add_argument("--port", type=int, default=8090)
    parser.add_argument("--arn", default=os.getenv("AGENTCORE_ARN", ""))
    parser.add_argument("--a2a-url", default=os.getenv("A2A_URL", "http://localhost:8080/"))
    parser.add_argument("--region", default=os.getenv("AWS_REGION", "us-east-1"))
    args = parser.parse_args()

    UnderwritingHandler.default_arn = args.arn
    UnderwritingHandler.default_a2a_url = args.a2a_url
    UnderwritingHandler.default_region = args.region

    server = http.server.ThreadingHTTPServer(("127.0.0.1", args.port), UnderwritingHandler)
    print(f"OmniUnderwrite POC running at http://127.0.0.1:{args.port}")
    server.serve_forever()


if __name__ == "__main__":
    main()

