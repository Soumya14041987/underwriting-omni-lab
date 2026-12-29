"""Underwriting agent. One file, two homes.

AgentCore Runtime (default): POST /invocations on port 8080.
kagent on EKS (SERVE=a2a): A2A protocol on port 8080.
"""

import json
import math
import os
import re
import uuid

import boto3
from botocore.config import Config
from strands import Agent, tool
from strands.models import BedrockModel

MODEL_ID = os.getenv("BEDROCK_MODEL_ID", "global.anthropic.claude-sonnet-4-6")
PROMPT_PREFIX = os.getenv("PROMPT_PREFIX", "/underwriting/prompts")
APPLICANT_ID = re.compile(r"[A-Za-z0-9-]{1,40}")

_clients: dict = {}


def client(name: str):
    if name not in _clients:
        region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")
        kwargs = {"config": Config(read_timeout=30, retries={"max_attempts": 2})}
        if region:
            kwargs["region_name"] = region
        _clients[name] = boto3.client(name, **kwargs)
    return _clients[name]


def call_lambda(function: str, payload: dict) -> dict:
    response = client("lambda").invoke(FunctionName=function, Payload=json.dumps(payload))
    body = json.loads(response["Payload"].read())
    if "FunctionError" in response:
        raise RuntimeError(f"{function} failed: {body.get('errorMessage', 'unknown error')}")
    if "error" in body:
        raise ValueError(f"{function}: {body['error']}")
    return body


@tool
def get_credit_score(applicant_id: str) -> dict:
    """Get the applicant's credit score from the bureau.

    Args:
        applicant_id: Applicant ID, for example A-1001.
    """
    if not APPLICANT_ID.fullmatch(applicant_id):
        raise ValueError("applicant_id may hold only letters, numbers and dashes")
    return call_lambda(os.getenv("BUREAU_FUNCTION", "underwriting-bureau"), {"applicant_id": applicant_id})


@tool
def get_risk_rating(credit_score: int, loan_amount: float) -> dict:
    """Get the risk tier and decision from the rating rules.

    Args:
        credit_score: Score returned by get_credit_score.
        loan_amount: Requested loan amount.
    """
    return call_lambda(
        os.getenv("RATING_FUNCTION", "underwriting-rating"),
        {"credit_score": credit_score, "loan_amount": loan_amount},
    )


def parameter(name: str) -> str:
    return client("ssm").get_parameter(Name=f"{PROMPT_PREFIX}/{name}")["Parameter"]["Value"]


def build_model() -> BedrockModel:
    """Create the BedrockModel, attaching Amazon Bedrock Guardrails when configured."""
    kwargs: dict = {"model_id": os.getenv("BEDROCK_MODEL_ID", MODEL_ID)}
    region = os.getenv("AWS_REGION") or os.getenv("AWS_DEFAULT_REGION")
    if region:
        kwargs["region_name"] = region
    guardrail_id = os.getenv("BEDROCK_GUARDRAIL_ID", "").strip()
    if guardrail_id:
        kwargs.update(
            guardrail_id=guardrail_id,
            guardrail_version=os.getenv("BEDROCK_GUARDRAIL_VERSION", "1").strip() or "1",
            guardrail_trace=os.getenv("BEDROCK_GUARDRAIL_TRACE", "enabled").strip() or "enabled",
            guardrail_redact_input=True,
        )
    return BedrockModel(**kwargs)


def build_agent(session_id: str | None = None) -> Agent:
    version = parameter("active").strip()  # read each time, so a prompt switch needs no redeploy
    return Agent(
        name="underwriting-agent",
        description="Recommends approve, refer or decline for a loan application.",
        model=build_model(),
        system_prompt=parameter(version),
        tools=[get_credit_score, get_risk_rating],
        trace_attributes={"session.id": session_id or str(uuid.uuid4()), "prompt.version": version},
    )


def evidence(messages: list) -> list:
    """What the tools really returned, so the answer can be checked against it."""
    names, found = {}, []
    for block in (b for m in messages for b in m.get("content", [])):
        if "toolUse" in block:
            names[block["toolUse"]["toolUseId"]] = block["toolUse"]["name"]
        elif "toolResult" in block:
            result = block["toolResult"]
            parts = [c["text"] if "text" in c else json.dumps(c.get("json")) for c in result.get("content", [])]
            found.append(
                {
                    "tool": names.get(result["toolUseId"], "unknown"),
                    "status": result.get("status", "success"),
                    "result": " ".join(parts),
                }
            )
    return found


def parse_application(payload: dict) -> tuple[str, float]:
    if not isinstance(payload, dict):
        raise ValueError("payload must be a JSON object")
    applicant_id = str(payload.get("applicant_id", ""))
    amount = payload.get("loan_amount")
    if not APPLICANT_ID.fullmatch(applicant_id):
        raise ValueError("applicant_id is required: letters, numbers and dashes")
    if isinstance(amount, bool) or not isinstance(amount, (int, float)) or not (0 < amount < math.inf):
        raise ValueError("loan_amount must be a number above 0")
    return applicant_id, amount


def serve_agentcore() -> None:
    from bedrock_agentcore.runtime import BedrockAgentCoreApp

    app = BedrockAgentCoreApp()

    @app.entrypoint
    def invoke(payload: dict, context) -> dict:
        try:
            applicant_id, amount = parse_application(payload)
        except ValueError as error:
            return {"error": str(error)}
        agent = build_agent(getattr(context, "session_id", None))
        answer = agent(f"Applicant {applicant_id} requests a loan of {amount}.")
        return {"recommendation": str(answer), "evidence": evidence(agent.messages)}

    app.run()


def serve_a2a() -> None:
    import uvicorn
    from strands.multiagent.a2a import A2AServer

    server = A2AServer(
        agent_factory=build_agent,
        host="0.0.0.0",  # inside a pod; the Service is cluster-internal
        port=8080,
        http_url=os.getenv("AGENT_URL", "http://underwriting-agent.kagent:8080/"),
        serve_at_root=True,
    )
    uvicorn.run(server.to_fastapi_app(), host="0.0.0.0", port=8080)


if __name__ == "__main__":
    serve_a2a() if os.getenv("SERVE") == "a2a" else serve_agentcore()
