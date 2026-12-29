"""Offline tests. No AWS calls."""

import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).parent.parent
sys.path.insert(0, str(ROOT / "agent"))
import underwriting_agent as agent  # noqa: E402


def load(name):
    spec = importlib.util.spec_from_file_location(name, ROOT / "lambdas" / name / "handler.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bureau, rating = load("bureau"), load("rating")


def test_bureau_score_is_stable_and_faults_work(monkeypatch):
    first = bureau.lambda_handler({"applicant_id": "A-1"}, None)
    assert first == bureau.lambda_handler({"applicant_id": "A-1"}, None)
    assert 500 <= first["credit_score"] <= 850
    monkeypatch.setenv("FAULT_MODE", "wrong_score")
    assert bureau.lambda_handler({"applicant_id": "A-1"}, None)["credit_score"] == 300
    monkeypatch.setenv("FAULT_MODE", "error")
    with pytest.raises(RuntimeError):
        bureau.lambda_handler({"applicant_id": "A-1"}, None)


@pytest.mark.parametrize(
    "score,amount,decision",
    [(720, 5000, "APPROVE"), (720, 100001, "REFER"), (650, 25000, "APPROVE"), (719, 25001, "REFER"), (649, 1, "DECLINE")],
)
def test_rating_rules(score, amount, decision):
    assert rating.lambda_handler({"credit_score": score, "loan_amount": amount}, None)["decision"] == decision


def test_bad_input_is_refused():
    assert "error" in rating.lambda_handler({"credit_score": "x", "loan_amount": 1}, None)
    assert "error" in rating.lambda_handler({"credit_score": 700, "loan_amount": float("nan")}, None)
    for bad in ("not-a-dict", {}, {"applicant_id": "A 1", "loan_amount": 5}, {"applicant_id": "A-1", "loan_amount": True},
                {"applicant_id": "A-1", "loan_amount": -5}):
        with pytest.raises(ValueError):
            agent.parse_application(bad)


def test_build_model_attaches_guardrail_when_set(monkeypatch):
    captured = {}

    class StubModel:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    monkeypatch.setattr(agent, "BedrockModel", StubModel)
    monkeypatch.setenv("AWS_REGION", "us-east-1")
    monkeypatch.setenv("BEDROCK_GUARDRAIL_ID", "gr-123456")
    monkeypatch.setenv("BEDROCK_GUARDRAIL_VERSION", "2")
    agent.build_model()
    assert captured["guardrail_id"] == "gr-123456"
    assert captured["guardrail_version"] == "2"
    assert captured["guardrail_trace"] == "enabled"
    assert captured["guardrail_redact_input"] is True
    assert captured["region_name"] == "us-east-1"


def test_evidence_comes_from_tool_results():
    messages = [
        {"content": [{"toolUse": {"toolUseId": "1", "name": "get_credit_score", "input": {}}}]},
        {"content": [{"toolResult": {"toolUseId": "1", "status": "error", "content": [{"text": "down"}]}}]},
    ]
    assert agent.evidence(messages) == [{"tool": "get_credit_score", "status": "error", "result": "down"}]


def test_a2a_server_publishes_agent_card(monkeypatch):
    from fastapi.testclient import TestClient
    from strands.multiagent.a2a import A2AServer

    monkeypatch.setenv("AWS_DEFAULT_REGION", "us-east-1")
    monkeypatch.setattr(agent, "parameter", lambda name: "v1" if name == "active" else "prompt")
    server = A2AServer(agent_factory=agent.build_agent, serve_at_root=True)
    card = TestClient(server.to_fastapi_app()).get("/.well-known/agent-card.json")
    assert card.json()["name"] == "underwriting-agent"
