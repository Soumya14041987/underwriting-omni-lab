"""Credit bureau stub. FAULT_MODE: empty, error, slow or wrong_score."""

import hashlib
import os
import time


def lambda_handler(event, context):
    applicant_id = str(event.get("applicant_id", "")).strip()
    if not applicant_id:
        return {"error": "applicant_id is required"}

    mode = os.environ.get("FAULT_MODE", "")
    if mode == "error":
        raise RuntimeError("Bureau system unavailable (injected fault)")
    if mode == "slow":
        time.sleep(8)

    # Same applicant always gets the same score, from 500 to 850.
    score = 500 + int(hashlib.sha256(applicant_id.encode()).hexdigest(), 16) % 351
    if mode == "wrong_score":
        score = 300
    return {"applicant_id": applicant_id, "credit_score": score}
