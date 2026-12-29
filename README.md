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

[Step-by-Step AWS Console Guide](docs/guide.md) · [Architecture](#-architecture) · [Quick Start](#-quick-start) · [Failure Drills](#-failure-drills) · [Cleanup](#-cleanup)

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

```mermaid
flowchart LR
    Client["Client / Load Generator<br/>(scripts/run_load.py)"] -->|"Invoke API"| AC["Bedrock AgentCore Runtime<br/>(service: underwriting-agent)"]
    Client -->|"A2A JSON-RPC"| EKS["Amazon EKS + kagent<br/>(service: underwriting-agent-eks)"]

    subgraph Shared["Shared AWS Services (us-east-1)"]
        Bedrock["Amazon Bedrock<br/>Claude Sonnet 4.6"]
        SSM["SSM Parameter Store<br/>/underwriting/prompts/{v1,v2,active}"]
        Bureau["Lambda: underwriting-bureau<br/>(FAULT_MODE switch)"]
        Rating["Lambda: underwriting-rating<br/>(Deterministic rules)"]
    end

    AC & EKS --> Bedrock
    AC & EKS --> SSM
    AC & EKS --> Bureau
    AC & EKS --> Rating

    AC & EKS & Bureau & Rating -->|"OTel + X-Ray Traces"| Omni["CloudWatch Transaction Search<br/>& CloudWatch Omni"]
```

---

## Key Features

- **One Container, Two Protocols:** Built once for `linux/arm64` ([`agent/Dockerfile`](agent/Dockerfile)) — serves AgentCore `POST /invocations` by default and switches to an A2A server when `SERVE=a2a`.
- **Evidence-Backed Responses:** Every AgentCore response returns both `"recommendation"` (LLM output) and `"evidence"` (verbatim tool results) so discrepancies stand out immediately.
- **Zero-Redeploy Prompt Switching:** Reads `/underwriting/prompts/active` from SSM Parameter Store on every request (`v1` strict grounding vs `v2` deliberately flawed fallback).
- **Fault-Injection Bureau Stub:** Toggle `FAULT_MODE` (`error`, `slow`, `wrong_score`) on `underwriting-bureau` to simulate outages, latency spikes, and bad upstream data.
- **Least-Privilege Shared IAM + EKS Pod Identity:** Single role ([`docs/iam/agent-trust.json`](docs/iam/agent-trust.json)) trusted by both `bedrock-agentcore.amazonaws.com` and `pods.eks.amazonaws.com`.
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

### 3. Generate Load Across Both Runtimes

```bash
# AgentCore Runtime
.venv/bin/python scripts/run_load.py --arn "$ARN" --count 20 --workers 4

# EKS + kagent (port-forward kagent-controller in another terminal)
kubectl port-forward -n kagent svc/kagent-controller 8083:8083
.venv/bin/python scripts/run_load.py --url http://localhost:8083/api/a2a/kagent/underwriting-agent/ --count 20
```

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
└── tests/                  # Offline unit tests for handlers, validation, evidence, and A2A card
```

---

## Cost & Cleanup

> [!WARNING]
> **EKS charges around `$0.23/hour`** (`$0.10/hr` control plane + `2 × t4g.large` Graviton nodes + EBS) until deleted. Bedrock, Lambda, AgentCore, and CloudWatch Omni ingestion are usage-billed.

Follow **Step 13** in **[`docs/guide.md`](docs/guide.md)** to tear down the `Agent` CRD, kagent PVCs, `terraform/eks/`, AgentCore runtime, Lambdas, logs, ECR, and your CloudWatch Omni space cleanly.
