"""Rating rules: score and amount in, risk tier and decision out."""

MAX_AUTO_AMOUNT = 100_000


def lambda_handler(event, context):
    try:
        score = int(event["credit_score"])
        amount = float(event["loan_amount"])
    except (KeyError, TypeError, ValueError):
        return {"error": "credit_score and loan_amount must be numbers"}
    if not (300 <= score <= 900) or not (0 < amount < float("inf")):
        return {"error": "credit_score or loan_amount is out of range"}

    if score >= 720:
        tier, decision, rule = "LOW", "APPROVE", "score 720 or more"
    elif score >= 650:
        tier = "MEDIUM"
        decision = "APPROVE" if amount <= 25_000 else "REFER"
        rule = "score 650 to 719, approve up to 25000"
    else:
        tier, decision, rule = "HIGH", "DECLINE", "score below 650"

    if decision == "APPROVE" and amount > MAX_AUTO_AMOUNT:
        decision, rule = "REFER", "amount above 100000 needs a person"

    return {"risk_tier": tier, "decision": decision, "rule": rule}
