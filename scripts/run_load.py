"""Send synthetic loan applications, several at a time.

AgentCore:  python scripts/run_load.py --arn RUNTIME_ARN
kagent:     python scripts/run_load.py --url http://localhost:8083/api/a2a/kagent/underwriting-agent/
"""

import argparse
import json
import random
import time
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor


def application(number: int) -> dict:
    return {"applicant_id": f"A-{1000 + number}", "loan_amount": random.choice([5000, 20000, 40000, 150000])}


def send_agentcore(arn: str, item: dict) -> str:
    import boto3

    response = boto3.client("bedrock-agentcore").invoke_agent_runtime(
        agentRuntimeArn=arn, runtimeSessionId=str(uuid.uuid4()), payload=json.dumps(item).encode()
    )
    return response["response"].read().decode()


def send_a2a(url: str, item: dict) -> str:
    text = f"Applicant {item['applicant_id']} requests a loan of {item['loan_amount']}."
    message = {"role": "user", "messageId": str(uuid.uuid4()), "parts": [{"kind": "text", "text": text}]}
    body = {"jsonrpc": "2.0", "id": str(uuid.uuid4()), "method": "message/send", "params": {"message": message}}
    request = urllib.request.Request(url, json.dumps(body).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=120) as response:
        reply = json.load(response)
    if "error" in reply:
        raise RuntimeError(reply["error"])
    return json.dumps(reply["result"])


def main() -> None:
    parser = argparse.ArgumentParser()
    target = parser.add_mutually_exclusive_group(required=True)
    target.add_argument("--arn", help="AgentCore runtime ARN")
    target.add_argument("--url", help="A2A address of the kagent agent")
    parser.add_argument("--count", type=int, default=10)
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()

    def run(number: int) -> bool:
        item, start = application(number), time.time()
        try:
            reply = send_agentcore(args.arn, item) if args.arn else send_a2a(args.url, item)
            ok = True
        except Exception as error:  # one bad call must not stop the load
            reply, ok = str(error), False
        print(f"{item['applicant_id']} {item['loan_amount']} {time.time() - start:.1f}s {reply[:200]}")
        return ok

    with ThreadPoolExecutor(args.workers) as pool:
        results = list(pool.map(run, range(args.count)))
    print(f"{sum(results)} of {len(results)} calls succeeded")


if __name__ == "__main__":
    main()
