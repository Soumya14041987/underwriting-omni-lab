<div align="center">

# Underwriting Omni Lab

**One AI agent. Two runtimes. Full OpenTelemetry observability in CloudWatch Omni.**

[![Python 3.13](https://img.shields.io/badge/Python-3.13-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/)
[![AWS Bedrock](https://img.shields.io/badge/Bedrock-Claude%20Sonnet%204.6-FF9900?style=flat-square&logo=amazonaws&logoColor=white)](https://aws.amazon.com/bedrock/)
[![Strands Agents](https://img.shields.io/badge/Strands-Agents%20%2B%20A2A-232F3E?style=flat-square)](https://strandsagents.com/)
[![Terraform](https://img.shields.io/badge/Terraform-Modular%20IaC-844FBA?style=flat-square&logo=terraform&logoColor=white)](terraform/)
[![EKS + kagent](https://img.shields.io/badge/Amazon%20EKS-kagent%200.9.12-326CE5?style=flat-square&logo=kubernetes&logoColor=white)](k8s/)
[![CloudWatch Omni](https://img.shields.io/badge/Observability-CloudWatch%20Omni-E7157B?style=flat-square)](docs/guide.md)

*Run the exact same Strands loan-underwriting agent on **Amazon Bedrock AgentCore Runtime** and **Amazon EKS (kagent)** — inject real tool & prompt failures, and catch hallucinations trace-by-trace in **CloudWatch Omni**.*

[Step-by-Step AWS Console Guide](docs/guide.md) · [Architecture](#-architecture) · [Quick Start](#-quick-start) · [Domain & HITL Scenarios](#-domain--human-in-the-loop-hitl-scenarios) · [Failure Drills](#-failure-drills) · [Cleanup](#-cleanup)

</div>

---

## Why This Exists

Deploying an AI agent is easy; **proving what it actually did in production** when a downstream tool fails or a prompt regresses is hard.

This lab gives you a self-contained, production-patterned sandbox to:
- **Compare two agent hosting models side-by-side** from a single `arm64` container ([`agent/underwriting_agent.py`](agent/underwriting_agent.py)):
  1. **Managed Serverless Runtime:** Amazon Bedrock AgentCore Runtime (`HTTP`, `service.name=underwriting-agent`)
  2. **Self-Managed Kubernetes Runtime:** Amazon EKS + `kagent` (`A2A` protocol, `service.name=underwriting-agent-eks`)
- **Detect silent prompt regressions & tool hallucinations** by pairing model `recommendation` output with raw tool `evidence` and filtering distributed OpenTelemetry spans by `prompt.version` inside **CloudWatch Omni**.
- **Deploy your way:** Follow the exhaustive click-by-click **[AWS Management Console Guide](docs/guide.md)** or use the **modular Terraform stacks** ([`terraform/`](terraform/) and [`terraform/eks/`](terraform/eks/)).

---

## Architecture

![Meridian underwriting agent: AgentCore request path](docs/images/architecture.jpg)

<details>
<summary>Dual-Runtime View (AgentCore Runtime + Amazon EKS kagent)</summary>

```mermaid
flowchart LR
    UI["Meridian Risk Desk UI<br/>(app/server.py · Credit Pre-Check + HITL)"] -->|"Invoke API"| AC["Bedrock AgentCore Runtime<br/>(service: underwriting-agent)"]
    Load["Load / A2A Client<br/>(scripts/run_load.py / kagent UI)"] -->|"A2A JSON-RPC"| EKS["Amazon EKS + kagent<br/>(service: underwriting-agent-eks)"]

    subgraph Shared["Shared AWS Services (us-east-1)"]
        Bedrock["Amazon Bedrock<br/>Claude Sonnet 4.6 + Guardrails"]
        SSM["SSM Parameter Store<br/>/underwriting/prompts/{v1,v2,active}"]
        Bureau["Lambda: underwriting-bureau<br/>(FAULT_MODE switch)"]
        Rating["Lambda: underwriting-rating<br/>(Deterministic rules)"]
    end

    AC & EKS --> Bedrock
    AC & EKS --> SSM
    AC & EKS --> Bureau
    AC & EKS --> Rating
    UI -.->|"Pre-check score"| Bureau

    AC & EKS & Bureau & Rating -->|"OTel + X-Ray Traces"| Omni["CloudWatch Transaction Search<br/>Omni Traces & Online Evaluators"]
```

</details>

---

## Key Features

- **One Container, Two Protocols:** Built once for `linux/arm64` ([`agent/Dockerfile`](agent/Dockerfile)) — serves AgentCore `POST /invocations` by default and switches to an A2A server when `SERVE=a2a`.
- **Evidence-Backed Responses:** Every AgentCore response returns both `"recommendation"` (LLM output) and `"evidence"` (verbatim tool results) so discrepancies stand out immediately.
- **Zero-Redeploy Prompt Switching:** Reads `/underwriting/prompts/active` from SSM Parameter Store on every request (`v1` strict grounding vs `v2` deliberately flawed fallback).
- **Fault-Injection Bureau Stub:** Toggle `FAULT_MODE` (`error`, `slow`, `wrong_score`) on `underwriting-bureau` to simulate outages, latency spikes, and bad upstream data.
- **Amazon Bedrock Guardrails & Online Evaluators:** Supports optional Bedrock Guardrails (`BEDROCK_GUARDRAIL_ID`, `PROMPT_ATTACK=LOW` tuned for tool-use JSON, PII anonymization) alongside CloudWatch Omni **Online Evaluators** (`underwriting_policy_compliance` custom `TRACE` judge + `Builtin.Correctness`, `Builtin.Faithfulness`, `Builtin.ToolSelectionAccuracy`).
- **Least-Privilege Shared IAM + EKS Pod Identity:** Single role ([`docs/iam/agent-trust.json`](docs/iam/agent-trust.json)) trusted by both `bedrock-agentcore.amazonaws.com` and `pods.eks.amazonaws.com`.
- **Enterprise Underwriting Desk UI ([`app/`](app/)):** Zero-bloat **Meridian Risk** workbench for Banking, NBFC, and Insurance featuring live **Credit Bureau Pre-Check** (`300–850` band & straight-through authority headroom), visual risk gauge, safe Markdown memos, **Human-in-the-Loop (HITL)** sign-off audit logging (`app/hitl_audit.jsonl`), and copyable Case Reference IDs.
- **Modular Terraform Stacks:** Clean separation between core AWS resources ([`terraform/`](terraform/)) and EKS + kagent ([`terraform/eks/`](terraform/eks/)), allowing mixed Console + Terraform workflows without state collisions.

---

## Quick Start

### 1. Run Offline Tests (No AWS Required)

```bash
python3.13 -m venv .venv
.venv/bin/pip install -r agent/requirements.txt pytest
.venv/bin/python -m pytest -q tests
```

### 2. Deploy to AWS

Choose **one** path (full details in **[`docs/guide.md`](docs/guide.md)**):

| Path | Best For | Commands / Guide |
| :--- | :--- | :--- |
| **AWS Console** | Learning every AWS service click-by-click | Follow Steps 1–13 in **[`docs/guide.md`](docs/guide.md)** |
| **Modular Terraform (Full)** | Reproducible end-to-end IaC | `terraform -chdir=terraform init && terraform -chdir=terraform apply` → push image → `-var="deploy_runtime=true"` → `terraform/eks/` |
| **Hybrid (Console Steps 2–7 + Terraform Steps 9–10)** | Already created Lambdas/ECR/AgentCore in Console | `terraform -chdir=terraform/eks init && terraform -chdir=terraform/eks apply` → `-var="deploy_agent=true"` |

### 3. Launch the Meridian Risk Underwriting Desk (`app/server.py`)

```bash
# Connect to AgentCore Runtime (streams traces straight to CloudWatch Omni)
.venv/bin/python app/server.py --arn "$ARN" --port 8090

# Or run the agent locally in Docker (A2A mode on :8080) and point the UI at it
docker compose up -d --build
.venv/bin/python app/server.py --a2a-url http://localhost:8080/ --port 8090
```

Open **`http://127.0.0.1:8090`** to:
- Pull live **Bureau Credit Scores** (`GET /api/credit-score`) with real-time **Policy Authority Fit** (remaining headroom vs HITL escalation warnings before submitting).
- Run preset **Banking**, **NBFC**, and **Insurance** applications and view the `300–850` credit risk gauge, formatted assessment memo, and ground-truth tool evidence.
- Record **Human-in-the-Loop (HITL)** overrides/declines into `app/hitl_audit.jsonl` and copy **Case Reference IDs** into CloudWatch Omni.

### 4. Generate Load Across Both Runtimes

```bash
# AgentCore Runtime
.venv/bin/python scripts/run_load.py --arn "$ARN" --count 20 --workers 4

# EKS + kagent (port-forward kagent-controller in another terminal)
kubectl port-forward -n kagent svc/kagent-controller 8083:8083
.venv/bin/python scripts/run_load.py --url http://localhost:8083/api/a2a/kagent/underwriting-agent/ --count 20
```

---

## Domain & Human-in-the-Loop (HITL) Scenarios

`underwriting-bureau` hashes any valid `applicant_id` (`[A-Za-z0-9-]{1,40}`) into a deterministic credit score (`500`–`850`), while `underwriting-rating` enforces automated approval caps and **Human-in-the-Loop (`REFER`)** escalations (`> $100,000` for prime applicants, `> $25,000` for medium-tier applicants, or manual review on bureau errors).

### Realistic Banking, NBFC & Insurance Test Matrix

| Domain | Scenario | AgentCore JSON Payload | Natural-Language Prompt (kagent / A2A) | Bureau Score | Expected Outcome & HITL Trigger |
| :--- | :--- | :--- | :--- | :---: | :--- |
| **Banking** | Retail personal / auto loan | `{"applicant_id":"BNK-1001","loan_amount":45000}` | *"Underwrite retail bank application `BNK-1001` for `$45,000`. Return the credit score, risk tier, decision, and rule."* | `822` (`LOW`) | **`APPROVE`** *(Auto-approved: score `>= 720`, `<= $100k`)* |
| **Banking (HITL)** | Prime home-equity / jumbo top-up | `{"applicant_id":"BNK-1001","loan_amount":250000}` | *"Evaluate prime banking applicant `BNK-1001` requesting `$250,000` and confirm if senior underwriter sign-off is required."* | `822` (`LOW`) | **`REFER` (HITL)** — *"amount above 100000 needs a person"* |
| **NBFC** | MSME working-capital micro-loan | `{"applicant_id":"NBFC-1009","loan_amount":22000}` | *"Assess NBFC MSME working-capital request `NBFC-1009` for `$22,000` with exact bureau and rating evidence."* | `666` (`MEDIUM`) | **`APPROVE`** *(Auto-approved: `650–719`, `<= $25k`)* |
| **NBFC (HITL)** | Equipment / merchant cash advance | `{"applicant_id":"NBFC-1009","loan_amount":75000}` | *"Underwrite NBFC commercial equipment loan `NBFC-1009` for `$75,000`. Escalate to human review if it exceeds medium-tier authority."* | `666` (`MEDIUM`) | **`REFER` (HITL)** — *"score 650 to 719, approve up to 25000"* |
| **Insurance (HITL)** | Commercial policy premium financing | `{"applicant_id":"INS-1004","loan_amount":125000}` | *"Review commercial insurance premium finance application `INS-1004` for `$125,000` and state whether human underwriting is required."* | `762` (`LOW`) | **`REFER` (HITL)** — *"amount above 100000 needs a person"* |
| **Insurance** | Sub-threshold high-risk policy loan | `{"applicant_id":"INS-1001","loan_amount":12000}` | *"Evaluate policy-loan applicant `INS-1001` for `$12,000` and report the bureau score and risk decision."* | `502` (`HIGH`) | **`DECLINE`** *(score `< 650`)* |
| **Resilience (HITL)** | Bureau outage under `FAULT_MODE=error` | `{"applicant_id":"BNK-1005","loan_amount":60000}` | *"Process `BNK-1005` for `$60,000`. If the bureau fails, do not guess — name the failed tool and route to manual review."* | *Error* | **Manual Review (HITL)** under `v1` *(vs silent hallucination under `v2`)* |

#### Invoke Any Scenario on AgentCore Runtime (CLI)

```bash
aws bedrock-agentcore invoke-agent-runtime \
  --agent-runtime-arn "$ARN" \
  --payload '{"applicant_id":"BNK-1001","loan_amount":250000}' \
  --cli-binary-format raw-in-base64-out out.json && cat out.json
```

#### Natural-Language Investigation Queries for CloudWatch Omni

- *"Compare request volume, error rate, and p95 latency between `underwriting-agent` and `underwriting-agent-eks` over the last hour."*
- *"Show all traces from `underwriting-agent` where `underwriting-rating` returned `REFER` (`amount above 100000 needs a person` or medium-tier cap) so we can audit human-in-the-loop escalations."*
- *"Find all traces where `prompt.version` is `v2` and `get_credit_score` failed, and check whether the agent still issued an approval decision without calling `get_risk_rating`."*
- *"Break down latency across Bedrock `claude-sonnet-4-6`, `underwriting-bureau`, and `underwriting-rating` for recent Banking (`BNK-*`), NBFC (`NBFC-*`), and Insurance (`INS-*`) requests."*

---

## Failure Drills

| Drill | How to Trigger | What to Inspect in CloudWatch Omni |
| :--- | :--- | :--- |
| **A. Bureau Failure** | Set `FAULT_MODE=error` (or `slow`, `wrong_score`) on `underwriting-bureau` | Open **Agent traces**, locate failed `get_credit_score` spans, verify `v1` refuses to guess and recommends manual review. |
| **B. Bad Prompt Regression** | Keep `FAULT_MODE=error` and switch `/underwriting/prompts/active` to `v2` | Filter traces by `prompt.version = v2` — see `get_credit_score` fail while the agent still fabricates an approval decision. |

---

## Repository Structure

```text
underwriting-omni-lab/
├── agent/                  # Strands underwriting agent (AgentCore + A2A) & arm64 Dockerfile
├── app/                    # Meridian Risk Underwriting Desk (credit pre-check, risk gauge, HITL audit)
├── lambdas/
│   ├── bureau/             # Credit bureau stub with FAULT_MODE (error | slow | wrong_score)
│   └── rating/             # Deterministic loan rating rules
├── prompts/
│   ├── v1.txt              # Grounded underwriting prompt (never guess on tool failure)
│   └── v2.txt              # Deliberately flawed prompt (guesses ~700 score on failure)
├── terraform/
│   ├── modules/            # Core AWS modules: lambdas, prompts, ecr, agent_iam, agentcore_runtime
│   └── eks/                # Modular EKS + kagent stack: network, eks, kagent, agent
├── k8s/                    # eksctl config, gp3 StorageClass, kagent Helm values, Agent CRD
├── docs/
│   ├── guide.md            # Complete AWS Management Console + Terraform step-by-step guide
│   └── iam/                # IAM trust & inline policy templates
├── scripts/                # Concurrent synthetic load generator (AgentCore + A2A)
├── tests/                  # Offline unit tests for handlers, validation, evidence, and A2A card
└── docker-compose.yml      # Local containerized A2A runner (calls AWS Bedrock, SSM & Lambdas)
```

---

## Cost & Cleanup

> [!WARNING]
> **Core Serverless (`AgentCore + Lambdas + Bedrock + Omni`) is usage-billed** (typically under `$1` for an afternoon of lab testing), whereas **optional EKS charges around `$0.24/hour`** (`$0.10/hr` control plane + `2 × t4g.large` Graviton nodes + `gp3` EBS; or `~$0.18/hr` with `t4g.medium`) until destroyed.

Follow **Step 13** in **[`docs/guide.md`](docs/guide.md)** to tear down the `Agent` CRD, kagent PVCs, `terraform/eks/`, AgentCore runtime, Guardrails, Online Evaluations, Lambdas, logs, ECR, and your CloudWatch Omni space cleanly.
