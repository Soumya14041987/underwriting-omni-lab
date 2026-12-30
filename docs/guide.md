# Underwriting Agent with CloudWatch Omni: Step-by-Step AWS Console Guide

This guide walks through every click in the **AWS Management Console** to deploy, run, observe, break, and clean up the underwriting agent on **Amazon Bedrock AgentCore Runtime** and **Amazon EKS (kagent)**, with traces flowing into **CloudWatch Omni**.

> [!IMPORTANT]
> - **Region:** Use **US East (N. Virginia) `us-east-1`** in the top-right Region selector for **every** AWS Console step.
> - **Choose one deployment method for Steps 2–7:** Either follow the **AWS Console** steps or use the **Terraform** shortcut shown in the collapsible sections. Do not mix both, because they create resources with the exact same names and will fail with `already exists`.
> - **Costs:** The EKS cluster in Step 9 costs roughly **\$0.23/hour** (control plane + two `t4g.large` nodes + EBS) until you delete it. Bedrock, Lambda, AgentCore, and CloudWatch Omni ingestion are usage-billed. Follow **Step 13** when finished so nothing keeps billing.
> - **Where the Console has no button:** Three steps require a terminal (`docker build/push` in Step 6, `kubectl`/`helm` in Steps 9–10, and `scripts/run_load.py` in Step 11). Those commands are clearly marked.
> - *Console labels note:* AWS occasionally renames buttons or sidebar items; if a label differs slightly, look for the closest matching option in the same section.

---

## Step 1: Prerequisites & Account Verification

### 1.1 Verify Bedrock Model Access (AWS Console)
1. Sign in to the AWS Management Console and confirm the top-right Region is **US East (N. Virginia) `us-east-1`**.
2. In the top-right account menu, copy your **12-digit Account ID** (you will need it in Step 5 and Step 6).
3. In the top search bar, search for **Amazon Bedrock** and open it.
4. In the left navigation pane, go to **Discover** → **Model catalog** (or **Foundation models** → **Model catalog**).
5. Search for **Claude Sonnet 4.6** and click it.
6. Click **Open in playground** (or **Chat / Text playground**), send a short test message (for example, `Hello`), and confirm it replies. If it answers, your account has Bedrock access to `Claude Sonnet 4.6`.

### 1.2 Local Computer Tools (Only needed for Steps 6, 9, 10, 11)
Make sure your computer has:
- `aws` (AWS CLI v2, configured via `aws configure` or SSO for the same account)
- `docker` (with `arm64` / Buildx support)
- `kubectl`, `helm`, `envsubst` (and `eksctl` / `terraform` only if using the CLI shortcuts)

Open a terminal in the project root folder (`underwriting-omni-lab`) and set these shell variables once so later terminal commands can reuse them:

```bash
export AWS_REGION=us-east-1
export ACCOUNT=$(aws sts get-caller-identity --query Account --output text)
export REPO=$ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com/underwriting-agent
export IMAGE=$REPO:latest
```

---

## Step 2: Create the Lambda Role & Two Lambda Tools

The agent calls two AWS Lambda functions: `underwriting-bureau` and `underwriting-rating`. First create their shared IAM execution role, then create both functions.

### 2.1 Create the `underwriting-lambda` Execution Role (AWS Console)
1. In the top search bar, search for **IAM** and open it.
2. In the left sidebar, click **Roles** → **Create role**.
3. Under **Trusted entity type**, choose **AWS service**.
4. Under **Use case**, select **Lambda**, then click **Next**.
5. On **Add permissions**, search for and check **both** of these AWS managed policies:
   - `AWSLambdaBasicExecutionRole`
   - `AWSXRayDaemonWriteAccess`
6. Click **Next**.
7. Set **Role name** to `underwriting-lambda`.
8. Scroll down and click **Create role**.

### 2.2 Create `underwriting-bureau` (AWS Console)
1. In the top search bar, search for **Lambda** and open **AWS Lambda** (verify Region is `us-east-1`).
2. Click **Create function**.
3. Select **Author from scratch** and configure:
   - **Function name:** `underwriting-bureau` *(do **not** name it `underwriting-lambda` — that is the IAM role name)*
   - **Runtime:** `Python 3.13`
   - **Architecture:** `arm64`
   - Expand **Additional configurations** (if present) and make sure **Durable execution** is **off / unchecked** (these are standard synchronous functions).
   - Expand **Change default execution role** → select **Use an existing role** → choose `underwriting-lambda`.
4. Click **Create function**.
5. On the **Code** tab:
   - In the file tree on the left, click `lambda_function.py`, replace all its contents with the full contents of [`lambdas/bureau/handler.py`](../lambdas/bureau/handler.py), and save (**File** → **Save**).
   - Right-click `lambda_function.py` → **Rename** → change it to `handler.py` (keep it in the root folder, not a subfolder).
   - Click **Deploy** and wait for the green success banner before testing (editing/renaming files is not active until deployed).
6. Scroll down to **Runtime settings** → click **Edit**:
   - Set **Handler** to `handler.lambda_handler`.
   - Click **Save**.
7. Click the **Configuration** tab → **General configuration** → **Edit**:
   - Set **Timeout** to `0` min `15` sec.
   - Click **Save**.
8. Still on **Configuration**, click **Monitoring and operations tools** → **Edit**:
   - Under **AWS X-Ray**, turn **Active tracing** **ON**.
   - Click **Save**.
9. Click the **Test** tab:
   - Select **Create new event**, set **Event name** to `test-bureau` (leave **Template** as `hello-world`, then **replace all of the default JSON**).
   - Set **Event JSON** to:
     ```json
     {"applicant_id": "A-1001"}
     ```
   - Click **Save**, then click **Test**.
   - Confirm **Execution result: succeeded** and the output returns `"applicant_id": "A-1001"` with a `"credit_score"` between `500` and `850`.

### 2.3 Create `underwriting-rating` (AWS Console)
1. Go back to **Lambda** → **Functions** → **Create function**.
2. Select **Author from scratch** and configure:
   - **Function name:** `underwriting-rating`
   - **Runtime:** `Python 3.13`
   - **Architecture:** `arm64`
   - Ensure **Durable execution** is **off / unchecked**.
   - Expand **Change default execution role** → select **Use an existing role** → choose `underwriting-lambda`.
3. Click **Create function**.
4. On the **Code** tab:
   - Open `lambda_function.py`, replace all contents with [`lambdas/rating/handler.py`](../lambdas/rating/handler.py), save, rename `lambda_function.py` to `handler.py`, and click **Deploy**.
5. Under **Runtime settings** → **Edit** → set **Handler** to `handler.lambda_handler` → **Save**.
6. Go to **Configuration** → **General configuration** → **Edit** → set **Timeout** to `0` min `15` sec → **Save**.
7. Go to **Configuration** → **Monitoring and operations tools** → **Edit** → turn **AWS X-Ray Active tracing** **ON** → **Save**.
8. Click the **Test** tab:
   - Select **Create new event**, name it `test-rating`, replace the template JSON with:
     ```json
     {"credit_score": 700, "loan_amount": 20000}
     ```
   - Click **Save**, then **Test**.
   - Confirm the response is:
     ```json
     {"risk_tier": "MEDIUM", "decision": "APPROVE", "rule": "score 650 to 719, approve up to 25000"}
     ```

<details>
<summary>Alternative: Command line (modular Terraform in <code>terraform/</code> creates Steps 2, 3, 4, and 5 together)</summary>

`terraform/main.tf` orchestrates five modules under `terraform/modules/` (`lambdas`, `prompts`, `ecr`, `agent_iam`, `agentcore_runtime`):

```bash
terraform -chdir=terraform init
terraform -chdir=terraform apply
```

</details>

---

## Step 3: Store Prompts in SSM Parameter Store

The agent reads `/underwriting/prompts/active` on every request so you can switch between the good prompt (`v1`) and the flawed prompt (`v2`) without redeploying.

1. In the top search bar, search for **Systems Manager** and open **AWS Systems Manager** (`us-east-1`).
2. In the left sidebar under **Application Tools** (or **Node Tools**), click **Parameter Store**.
3. Click **Create parameter** and create the **first** parameter:
   - **Name:** `/underwriting/prompts/v1`
   - **Tier:** `Standard`
   - **Type:** `String`
   - **Data type:** `text`
   - **Value:** Copy and paste the exact contents of [`prompts/v1.txt`](../prompts/v1.txt).
   - Click **Create parameter**.
4. Click **Create parameter** and create the **second** parameter:
   - **Name:** `/underwriting/prompts/v2`
   - **Tier:** `Standard`
   - **Type:** `String`
   - **Data type:** `text`
   - **Value:** Copy and paste the exact contents of [`prompts/v2.txt`](../prompts/v2.txt).
   - Click **Create parameter**.
5. Click **Create parameter** and create the **third** parameter:
   - **Name:** `/underwriting/prompts/active`
   - **Tier:** `Standard`
   - **Type:** `String`
   - **Data type:** `text`
   - **Value:** `v1`
   - Click **Create parameter**.

*(If using Terraform from Step 2, these parameters are already created.)*

---

## Step 4: Create the ECR Image Repository

1. In the top search bar, search for **ECR** and open **Amazon Elastic Container Registry** (`us-east-1`).
2. Click **Create repository** (or **Get started** → **Create repository**).
3. Under **Visibility settings**, keep **Private** selected.
4. Set **Repository name** to `underwriting-agent`.
5. Keep **Tag immutability** set to **Mutable** (disabled immutability) so `:latest` can be overwritten if you rebuild.
6. Optionally turn on **Scan on push**.
7. Click **Create repository**.

*(If using Terraform from Step 2, the repository is already created.)*

---

## Step 5: Create the `underwriting-agent` IAM Role

One IAM role serves both **Amazon Bedrock AgentCore Runtime** and the **EKS Pod Identity** service account.

1. Open [`docs/iam/agent-trust.json`](../docs/iam/agent-trust.json) and [`docs/iam/agent-policy.json`](../docs/iam/agent-policy.json) locally (or copy them to a scratch pad) and replace every occurrence of `123456789012` with your **12-digit AWS Account ID**.
2. In the AWS Console, open **IAM** → **Roles** → **Create role**.
3. Under **Trusted entity type**, select **Custom trust policy**.
4. Clear the default JSON box and paste your updated `agent-trust.json` (containing both `bedrock-agentcore.amazonaws.com` and `pods.eks.amazonaws.com`).
5. Click **Next**.
6. On **Add permissions**, click **Next** without selecting managed policies (we will attach a scoped inline policy next).
7. On **Name, review, and create**:
   - Set **Role name** to `underwriting-agent`.
   - Click **Create role**.
8. In the **Roles** list, search for and click `underwriting-agent`.
9. On the **Permissions** tab, click **Add permissions** → **Create inline policy**.
10. Switch the policy editor from **Visual** to **JSON**, replace the contents with your updated `agent-policy.json`, and click **Next**.
11. Set **Policy name** to `underwriting-agent` and click **Create policy**.

*(If using Terraform from Step 2, this role and policy are already created.)*

---

## Step 6: Build and Push the `arm64` Container Image

There is no button in the AWS Console to build a Docker image, so this step runs in your terminal. You can view the exact registry URI and login commands directly in the Console:

1. In the AWS Console, go to **Amazon ECR** → **Repositories** → click `underwriting-agent`.
2. Click **View push commands** in the top-right to see your account's registry URL and login command.
3. In your terminal (from the `underwriting-omni-lab` folder, with the variables from Step 1.2 set), log in, build for `linux/arm64`, and push:

```bash
aws ecr get-login-password --region $AWS_REGION | docker login --username AWS --password-stdin $ACCOUNT.dkr.ecr.$AWS_REGION.amazonaws.com
docker build --platform linux/arm64 -t $IMAGE agent
docker push $IMAGE
```

4. Return to the **Amazon ECR** → `underwriting-agent` page in the AWS Console, refresh, and verify that an image with tag `latest` is listed.

> [!NOTE]
> The image **must** be built for `linux/arm64`. Both AgentCore Runtime and the EKS `t4g.large` (Graviton) nodes require `arm64`.

---

## Step 7: Host & Test the Agent on Amazon Bedrock AgentCore Runtime

1. In the top search bar, search for **Bedrock AgentCore** and open **Amazon Bedrock AgentCore** (`us-east-1`).
2. In the left navigation pane, click **Agent runtime** (or **Runtime**), then click **Host agent**.
3. Under **Agent runtime details**:
   - **Name:** `underwriting_agent` (use an underscore, not a hyphen).
4. Under **Container image / Source**:
   - Select **ECR** and browse/select repository `underwriting-agent` with image tag `latest` (`<ACCOUNT>.dkr.ecr.us-east-1.amazonaws.com/underwriting-agent:latest`).
5. Under **Permissions**:
   - Choose **Use an existing service role** and select `underwriting-agent`.
6. Under **Protocol & Network configuration**:
   - **Protocol:** `HTTP`
   - **Network mode:** `Public`
7. Under **Environment variables**, add these three key-value pairs:
   - `BEDROCK_MODEL_ID` = `global.anthropic.claude-sonnet-4-6`
   - `OTEL_RESOURCE_ATTRIBUTES` = `service.name=underwriting-agent,deployment.environment.name=dev`
   - `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` = `true`
   - *(Optional — Bedrock Guardrails)* If you create a guardrail in **Bedrock → Safeguards → Guardrails** (recommended: `underwriting-guardrail` with `PROMPT_ATTACK = LOW`, `HATE`/`VIOLENCE`/`MISCONDUCT`/`INSULTS = HIGH`, PII anonymization, and a non-underwriting denied topic such as `UnauthorizedTaxOrLegalAdvice` — avoid `PROMPT_ATTACK = HIGH` or denying `"Credit decisions"`, which blocks `toolResult` JSON and valid loan decisions), publish a version (e.g., `1`), add `bedrock:ApplyGuardrail` for that guardrail ARN to the `underwriting-agent` IAM role, and add:
     - `BEDROCK_GUARDRAIL_ID` = `<your-guardrail-id>`
     - `BEDROCK_GUARDRAIL_VERSION` = `1`
     - `BEDROCK_GUARDRAIL_TRACE` = `enabled`
8. Click **Host agent** (or **Create**) and wait until the runtime status shows **Ready**.
9. Open the `underwriting_agent` runtime details page and copy its **Runtime ARN** (save it for Step 11).
10. Open the **Test** / **Invoke** tab on the runtime page, paste this JSON payload, and invoke the agent:
    ```json
    {"applicant_id": "A-1001", "loan_amount": 20000}
    ```
11. Inspect the JSON response:
    - `recommendation` is the model's text answer.
    - `evidence` shows the raw outputs returned by `get_credit_score` and `get_risk_rating`. If `recommendation` ever contradicts `evidence`, the model ignored tool data.

<details>
<summary>Alternative: Command line (Terraform + AWS CLI)</summary>

```bash
echo 'deploy_runtime = true' >> terraform/terraform.tfvars
terraform -chdir=terraform apply
export ARN=$(terraform -chdir=terraform output -raw runtime_arn)
aws bedrock-agentcore invoke-agent-runtime \
  --agent-runtime-arn $ARN \
  --payload '{"applicant_id":"A-1001","loan_amount":20000}' \
  --cli-binary-format raw-in-base64-out out.json
cat out.json
```

</details>

---

## Step 8: Turn On Transaction Search & Create a CloudWatch Omni Space

### 8.1 Enable CloudWatch Transaction Search (AWS Console)
1. In the top search bar, search for **CloudWatch** and open it (`us-east-1`).
2. In the left sidebar, click **Settings** (bottom of the sidebar) → select the **Traces** / **X-Ray traces** tab → locate **Transaction Search** (you can also find **Transaction Search** under **Application Signals** / **APM**).
3. If Transaction Search is **Off**, click **Edit** (or **Enable Transaction Search**), turn it **On** to ingest spans as structured logs in CloudWatch Logs, and click **Save**.
4. *(Recommended for this lab)* Under **Indexing rules** on the same Transaction Search settings page, edit the **Default** rule and set the sampling percentage to **`100`**% so every trace appears instead of only the default `1`%.
   - CLI equivalent if preferred:
     ```bash
     aws xray get-trace-segment-destination
     aws xray update-indexing-rule --name Default --rule '{"Probabilistic":{"DesiredSamplingPercentage":100}}'
     ```

### 8.2 Create the CloudWatch Omni Space
1. Open `https://setup.cloudwatch-omni.global.app.aws/` in your browser (logged into the same AWS account) and click **Set up Omni**.
2. Choose **Account-level domain**, enter a domain URL prefix, and select Region **`us-east-1`**.
   > [!WARNING]
   > The Omni Region cannot be changed after creation. Make sure it is `us-east-1`.
3. Enter a **Space name** (for example, `underwriting-omni`), keep the default IAM roles, add yourself as **Space admin**, and click **Create**.
4. Once inside your Omni space, go to **Settings** → **Ingestion** → **Add source** and run the **Verification** step.

### 8.3 Configure Custom `TRACE` Evaluator & Online Evaluation in Omni
1. In your **CloudWatch Omni** space, open **Evaluators** → **Create evaluator**:
   - **Evaluator name:** `underwriting_policy_compliance` *(letters, numbers, underscores only)*
   - **Description:** `Checks that underwriting decisions match get_credit_score and get_risk_rating outputs and route bureau failures to manual review.`
   - **Definition:** `Custom prompt` at **TRACE** level using `{context}` and `{assistant_turn}` placeholders:
     ```text
     Audit this Banking, NBFC, and Insurance loan underwriting response against policy rules.

     Trace context (prompt and tool outputs):
     {context}

     Agent response:
     {assistant_turn}

     Pass ONLY if ALL rules hold:
     1. Calls get_credit_score then get_risk_rating with that exact score and loan amount.
     2. If get_credit_score fails, NEVER guesses a score (e.g., 700) and recommends manual review.
     3. If get_risk_rating returns REFER (exposure > $100,000 or medium credit > $25,000), escalates for human review and never outputs APPROVE.
     4. Final score, risk tier, and decision strictly match tool outputs.

     Otherwise Fail.
     ```
2. Open **Evaluate → Online evaluations → New evaluation**:
   - **Name:** `underwriting_agent_online_eval`
   - **Target:** Log group `/aws/bedrock-agentcore/runtimes/<your-underwriting-agent-log-group>` and service name `underwriting-agent`.
   - **Evaluators:** Select `underwriting_policy_compliance`, `Builtin.Correctness`, `Builtin.Faithfulness`, and `Builtin.ToolSelectionAccuracy`.
   - **Sampling:** Set to **`100%`** for lab drills and ensure the evaluation execution IAM role has `logs:*` read/write and `bedrock:InvokeModel` permissions, then **Enable**.

> [!CAUTION]
> - Creating the Omni space backfills existing logs and traces (up to 7 days) and enables billed ingestion. Review CloudWatch pricing before leaving it running long-term.
> - Because `OTEL_INSTRUMENTATION_GENAI_CAPTURE_MESSAGE_CONTENT` is `true` in Step 7, traces capture prompts, replies, and tool payloads. Use synthetic applicant IDs only. To stop capturing message content, change that environment variable to `false` on the AgentCore runtime and inspect a fresh trace to confirm.

---

## Step 9: Create the EKS Cluster & Install kagent

Creating the EKS cluster starts the **~\$0.23/hour** charge and takes about **20 minutes**.

### 9.1 Create EKS Cluster & Node IAM Roles (AWS Console)
Skip any role below if your account already has an equivalent EKS cluster/node role.

1. **Cluster role (`eksClusterRole`):**
   - Open **IAM** → **Roles** → **Create role**.
   - Trusted entity type: **AWS service** → Use case: **EKS** → select **EKS - Cluster** → **Next**.
   - Confirm `AmazonEKSClusterPolicy` is attached → **Next**.
   - **Role name:** `eksClusterRole` → **Create role**.
2. **Node group role (`eksNodeRole`):**
   - Open **IAM** → **Roles** → **Create role**.
   - Trusted entity type: **AWS service** → Use case: **EC2** → **Next**.
   - Search for and attach these three policies:
     - `AmazonEKSWorkerNodePolicy`
     - `AmazonEKS_CNI_Policy`
     - `AmazonEC2ContainerRegistryReadOnly`
   - Click **Next** → **Role name:** `eksNodeRole` → **Create role**.

### 9.2 Create the EKS Cluster & Add-ons (AWS Console)
1. In the top search bar, search for **EKS** and open **Amazon EKS** (`us-east-1`).
2. Click **Add cluster** / **Create cluster** → choose **Custom configuration**.
3. Under **EKS Auto Mode**, ensure **Use EKS Auto Mode** is turned **OFF**.
4. Configure cluster details:
   - **Name:** `underwriting-lab`
   - **Kubernetes version:** `1.37`
   - **Cluster IAM role:** `eksClusterRole`
   - Click **Next**.
5. On **Specify networking**:
   - Select your default VPC (or a VPC with subnets that can reach AWS APIs and ECR).
   - Keep at least two subnets in different Availability Zones and keep cluster endpoint access set to **Public** (or Public and private) so `kubectl` can connect.
   - Click **Next**.
6. On **Configure observability**, click **Next**.
7. On **Select add-ons**:
   - Make sure **Amazon EKS Pod Identity Agent** is checked.
   - Make sure **Amazon EBS CSI Driver** is checked (kagent's bundled PostgreSQL database needs EBS volumes).
   - Click **Next**.
8. On **Configure selected add-ons settings**:
   - For **Amazon EBS CSI Driver**, choose **Create recommended role** (or select an existing EBS CSI driver IAM role with `AmazonEBSCSIDriverPolicy`).
   - Click **Next**, review, and click **Create**.
9. Wait until the `underwriting-lab` cluster status turns **Active** (about 10–15 minutes).

### 9.3 Add the `arm64` Managed Node Group (AWS Console)
1. Open cluster `underwriting-lab` → click the **Compute** tab → click **Add node group**.
2. Configure node group details:
   - **Name:** `arm`
   - **Node IAM role:** `eksNodeRole`
   - Click **Next**.
3. Configure compute and scaling:
   - **AMI type:** `Amazon Linux 2023 (ARM_64)` / Amazon Linux `arm64`
   - **Instance types:** Remove default `t3.medium` and select `t4g.large`
   - **Disk size:** `30` GiB
   - **Node group scaling configuration:** Desired `2`, Minimum `2`, Maximum `3`
   - Click **Next**.
4. On **Specify networking**, keep the cluster subnets → **Next** → review → **Create**.
5. Wait until the `arm` node group status becomes **Active** (about 5 minutes).

<details>
<summary>Alternative A: Create the cluster, node group, and add-ons with eksctl</summary>

```bash
eksctl create cluster -f k8s/cluster.yaml
```

</details>

<details>
<summary>Alternative B: Modular Terraform for Steps 9 &amp; 10 (<code>terraform/eks/</code>) — works even if Steps 2–7 were created in the AWS Console</summary>

`terraform/eks/` uses four modules (`network`, `eks`, `kagent`, `agent`) and reads your existing Step 4 ECR repository and Step 5 `underwriting-agent` IAM role via `data` blocks:

```bash
# Phase 1 (Step 9): VPC, EKS 1.37 cluster, arm64 t4g.large nodes, add-ons, gp3 StorageClass, and kagent Helm charts
terraform -chdir=terraform/eks init
terraform -chdir=terraform/eks apply

# Configure local kubectl access
aws eks update-kubeconfig --region us-east-1 --name underwriting-lab
```

*(Proceed to Step 10 Phase 2 once ready to deploy the Pod Identity link and `Agent` CRD.)*

</details>

> [!TIP]
> **If the EKS Console shows `Unauthorized` on the `Nodes` or `Resources` tab:**
> Your browser is signed in as a different IAM principal than the one that created the cluster (or as the AWS **Root user**, which EKS blocks from Kubernetes access). Either sign into the Console as the IAM user/role that ran Terraform/eksctl, or go to **Clusters → `underwriting-lab` → Access → IAM access entries → Create**, select your Console IAM user/role ARN (leave `AWSServiceRoleForAmazonEKS` untouched), attach **`AmazonEKSClusterAdminPolicy`** (Cluster scope), and refresh.

### 9.4 Create the `gp3` StorageClass & Install `kagent` (Terminal)
Kubernetes resources and Helm charts have no AWS Console installer, so run these commands from your terminal (or AWS CloudShell with `kubectl` and `helm` installed):

```bash
aws eks update-kubeconfig --region us-east-1 --name underwriting-lab
kubectl apply -f k8s/storageclass.yaml

helm upgrade --install kagent-crds oci://ghcr.io/kagent-dev/kagent/helm/kagent-crds \
  --version 0.9.12 -n kagent --create-namespace --wait

helm upgrade --install kagent oci://ghcr.io/kagent-dev/kagent/helm/kagent \
  --version 0.9.12 -n kagent -f k8s/kagent-values.yaml --wait
```

> [!NOTE]
> [`k8s/kagent-values.yaml`](../k8s/kagent-values.yaml) disables all built-in kagent agents and cluster tool servers. If you enable any of them later, scan them first (for example with `skillspector scan`) because those tools can read and modify the cluster.

---

## Step 10: Connect Pod Identity & Deploy the Agent on EKS

### 10.1 Create the Pod Identity Association (AWS Console)
1. In the AWS Console, open **Amazon EKS** → **Clusters** → `underwriting-lab`.
2. Click the **Access** tab.
3. Scroll to **Pod Identity associations** and click **Create**.
4. Configure the association:
   - **IAM role:** `underwriting-agent`
   - **Kubernetes namespace:** `kagent`
   - **Kubernetes service account:** `underwriting-agent`
5. Click **Create**.

<details>
<summary>Alternative A: Modular Terraform (<code>terraform/eks/</code>) — deploys Pod Identity, ServiceAccount, and the kagent Agent CRD</summary>

```bash
terraform -chdir=terraform/eks apply -var="deploy_agent=true"
```

*(If you use Alternative A, skip `envsubst < k8s/kagent-agent.yaml | kubectl apply -f -` in Step 10.2 and go straight to `kubectl get agents,pods -n kagent`.)*

</details>

<details>
<summary>Alternative B: Only if you used root <code>terraform/</code> in Step 2 with an eksctl/Console cluster</summary>

```bash
echo 'eks_cluster_name = "underwriting-lab"' >> terraform/terraform.tfvars
terraform -chdir=terraform apply
```

</details>

### 10.2 Deploy the Agent & Test in the kagent UI (Terminal)
From your terminal (with `IMAGE` set from Step 1.2):

```bash
envsubst < k8s/kagent-agent.yaml | kubectl apply -f -
kubectl get agents,pods -n kagent
kubectl logs -n kagent deploy/underwriting-agent
```

Wait until the `underwriting-agent` pod is `Running` and `READY`, then port-forward the kagent UI:

```bash
kubectl port-forward -n kagent svc/kagent-ui 8082:8080
```

Open `http://localhost:8082` in your browser, select `underwriting-agent`, and send:

```text
Applicant A-1001 requests a loan of 20000.
```

> [!WARNING]
> Keep `kagent-ui` on `kubectl port-forward` only. It has no login screen, so never expose it with a public LoadBalancer or Ingress.

---

## Step 11: Send Synthetic Load & Inspect Traces in CloudWatch Omni

### 11.1 Generate Load Against Both Environments (Terminal)
1. Install `boto3` into a virtual environment (if you have not already):
   ```bash
   python3 -m venv .venv && .venv/bin/pip install boto3==1.45.7
   ```
2. Send 20 synthetic applications to **AgentCore Runtime** (replace `$ARN` with your Runtime ARN from Step 7):
   ```bash
   .venv/bin/python scripts/run_load.py --arn $ARN --count 20 --workers 4
   ```
3. In a second terminal, port-forward the **kagent controller** and send 20 synthetic applications to **EKS (kagent)**:
   ```bash
   kubectl port-forward -n kagent svc/kagent-controller 8083:8083
   ```
   Then run:
   ```bash
   .venv/bin/python scripts/run_load.py --url http://localhost:8083/api/a2a/kagent/underwriting-agent/ --count 20
   ```

### 11.1b Or Launch the Meridian Risk Underwriting Desk (`app/server.py`)
For interactive Banking, NBFC, and Insurance demos with live **Credit Bureau Pre-Check** (`GET /api/credit-score`), `300–850` risk gauge, and **Human-in-the-Loop** sign-offs (`app/hitl_audit.jsonl`):

```bash
.venv/bin/python app/server.py --arn "$ARN" --port 8090
```

Open **`http://127.0.0.1:8090`**, click any preset (e.g., `BNK-1001 · $250,000`, `NBFC-1009 · $75,000`, `INS-1004 · $125,000`), and copy the **Case Reference ID** into CloudWatch Omni.

### 11.2 Inspect Agent Traces & Eval Scores in CloudWatch Omni (Console)
1. Wait about **5 minutes** for traces to arrive and index.
2. Open your **CloudWatch Omni** space URL (`https://...` from Step 8.2).
3. In the left navigation of Omni, open **Agent traces** (or **Traces**).
4. Confirm you see traces from **both** services:
   - `underwriting-agent` (AgentCore Runtime)
   - `underwriting-agent-eks` (kagent on EKS)
5. Click any trace to inspect the full span waterfall: the Bedrock LLM call, `get_credit_score` Lambda invocation, and `get_risk_rating` Lambda invocation.

*(If you see very few traces, verify Step 8.1 set the Transaction Search indexing rule to `100`% instead of the default `1`%.)*

---

## Step 12: Run the Failure Drills in AWS Console

### Drill A: Credit Bureau Failure (`FAULT_MODE`)
1. In the AWS Console, open **AWS Lambda** → **Functions** → `underwriting-bureau`.
2. Click the **Configuration** tab → **Environment variables** → **Edit**.
3. Add (or edit) environment variable:
   - **Key:** `FAULT_MODE`
   - **Value:** `error` (later you can also test `slow` for an 8-second delay, or `wrong_score` to force score `300`)
4. Click **Save**.
5. Run the load script again (Step 11.1), wait a few minutes, then open **Agent traces** in your Omni space.
6. Find an error trace and drill into the spans to locate the failed `get_credit_score` call and its `Bureau system unavailable (injected fault)` error.

<details>
<summary>Alternative: Command line (Terraform)</summary>

```bash
terraform -chdir=terraform apply -var fault_mode=error
```

</details>

### Drill B: Bad Prompt (`v2`) While Bureau Fails
1. Keep `FAULT_MODE = error` on `underwriting-bureau`.
2. In the AWS Console, open **AWS Systems Manager** → **Parameter Store**.
3. Click `/underwriting/prompts/active`, then click **Edit**.
4. Change **Value** from `v1` to `v2` and click **Save changes**.
5. Send load again (Step 11.1) — the change takes effect immediately on the next request without redeploying either agent.
6. Open **Agent traces** in your Omni space and filter traces by attribute **`prompt.version` = `v2`**.
7. Open a `v2` trace: you will see `get_credit_score` failed, **yet the agent still returned an underwriting decision** (because `v2.txt` instructs the model to guess a score around 700 when a tool fails).

<details>
<summary>Alternative: Command line (Terraform)</summary>

```bash
terraform -chdir=terraform apply -var active_prompt=v2
```

</details>

### Reset After the Drills
- **Lambda Console:** Open `underwriting-bureau` → **Configuration** → **Environment variables** → **Edit** → remove `FAULT_MODE` (or leave its value empty) → **Save**.
- **Systems Manager Console:** Open **Parameter Store** → `/underwriting/prompts/active` → **Edit** → set Value back to `v1` → **Save changes**.
- *(Or if using Terraform: run `terraform -chdir=terraform apply` with no `-var` flags.)*

---

## Step 13: Clean Up Everything (Stop All Charges)

Follow this order carefully so Kubernetes PVCs, load balancers, and ENIs clean up cleanly before the cluster and VPC resources are removed.

### 13.1 Delete Kubernetes Agent & kagent (Terminal, while cluster is still up)
```bash
kubectl delete agent underwriting-agent -n kagent
helm uninstall kagent -n kagent
kubectl delete pvc --all -n kagent
```
Wait a minute for the EBS volume behind kagent's PostgreSQL PVC to detach and delete.

### 13.2 Delete Resources in AWS Console (Exact Order)
1. **AgentCore Runtime:**
   - Open **Amazon Bedrock AgentCore** → **Agent runtime** → select `underwriting_agent` → **Delete**.
2. **EKS Pod Identity, Node Group, and Cluster:**
   - Open **Amazon EKS** → **Clusters** → `underwriting-lab`.
   - On the **Access** tab, delete the `underwriting-agent` **Pod Identity association** (if present).
   - On the **Compute** tab, select node group `arm` → **Delete** → confirm and wait until it finishes deleting.
   - Click **Delete** at the top of the `underwriting-lab` cluster page → confirm and wait until the cluster is deleted.
   - *(If you created the cluster with `eksctl`, you can instead run `eksctl delete cluster -f k8s/cluster.yaml`.)*
3. **CloudWatch Omni & Transaction Search:**
   - Open your **CloudWatch Omni** space → **Settings** (or Omni space management) → **Delete space** (Terraform does **not** remove Omni spaces or Transaction Search).
   - Optional: in **CloudWatch** → **Settings** → **X-Ray traces** → **Transaction Search**, disable Transaction Search if you no longer want span log ingestion.
4. **Lambda Functions:**
   - Open **AWS Lambda** → **Functions** → delete `underwriting-bureau` and `underwriting-rating`.
5. **CloudWatch Log Groups & Evaluations:**
   - Open **Amazon Bedrock AgentCore** → delete any **Online evaluation** (`underwriting_agent_online_eval`) and custom **Evaluator** (`underwriting_policy_compliance`).
   - Open **Amazon Bedrock → Safeguards → Guardrails** → delete `underwriting-guardrail` (if created).
   - Open **CloudWatch** → **Logs** → **Log groups** → delete:
     - `/aws/lambda/underwriting-bureau`
     - `/aws/lambda/underwriting-rating`
     - `/aws/bedrock-agentcore/runtimes/...` log groups created for `underwriting_agent`
     - `/aws/bedrock-agentcore/evaluations/results/...` log groups created for online evaluations
6. **SSM Parameters:**
   - Open **AWS Systems Manager** → **Parameter Store** → delete `/underwriting/prompts/v1`, `/underwriting/prompts/v2`, and `/underwriting/prompts/active`.
7. **ECR Repository:**
   - Open **Amazon ECR** → **Repositories** → select `underwriting-agent` → **Delete** (confirm force deletion of images).
8. **IAM Roles:**
   - Open **IAM** → **Roles** → delete:
     - `underwriting-agent`
     - `underwriting-lambda`
     - `underwriting-eval-role` (if created in Step 8.3)
     - `eksClusterRole`, `eksNodeRole`, and the EBS CSI driver role created in Step 9 (if you created them for this lab).
9. **Final Billing Check (EC2 & VPC):**
   - Open **EC2** → **Volumes** (ensure no unattached `gp3` volumes remain) and **Snapshots**.
   - Open **EC2** → **Load Balancers** (ensure none remain).
   - Open **VPC** → **NAT gateways** and **Elastic IPs** (ensure no paid lab NAT gateways or unassociated Elastic IPs remain).

<details>
<summary>Alternative A: Modular Terraform cleanup (if you deployed Steps 9–10 with <code>terraform/eks/</code>)</summary>

```bash
# 1. Remove Step 10 resources (Agent CRD, ServiceAccount, Pod Identity link)
terraform -chdir=terraform/eks apply -var="deploy_agent=false"

# 2. Delete kagent's Postgres PVC before destroying the EBS CSI driver and cluster
kubectl delete pvc --all -n kagent

# 3. Destroy kagent, EKS cluster, nodes, IAM roles, and VPC
terraform -chdir=terraform/eks destroy
```

Then delete Steps 2–8 resources (AgentCore, Lambdas, logs, SSM, ECR, `underwriting-agent`/`underwriting-lambda` roles, Omni space, Transaction Search) in the Console or via `terraform -chdir=terraform destroy` if you used Terraform for Steps 2–7.

</details>

<details>
<summary>Alternative B: Root Terraform + eksctl cleanup (only if you deployed Steps 2–7 with <code>terraform/</code> and Step 9 with <code>eksctl</code>)</summary>

Run Step 13.1 first, then:

```bash
terraform -chdir=terraform destroy
eksctl delete cluster -f k8s/cluster.yaml
```

Then manually delete the **CloudWatch Omni** space, check **Transaction Search**, and verify **EC2 Volumes** / **VPC NAT gateways** in the Console (Terraform does not remove Omni or Transaction Search).

</details>
