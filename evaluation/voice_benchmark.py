"""Compare alert behavior on separate authored transcript probes, not field data."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentic import triage
from twilio_relay import RelaySession


def ratio(numerator, denominator):
    return numerator / denominator if denominator else None


def score(rows):
    tp = fp = fn = tn = 0
    for expected, actual in rows:
        if expected and actual:
            tp += 1
        elif actual:
            fp += 1
        elif expected:
            fn += 1
        else:
            tn += 1
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, precision=ratio(tp, tp+fp),
                recall=ratio(tp, tp+fn), f1=ratio(2*tp, 2*tp+fp+fn),
                fpr=ratio(fp, fp+tn), fnr=ratio(fn, fn+tp))


def main():
    cases_path = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).with_name("voice_cases.json")
    cases = json.loads(cases_path.read_text())
    results = []
    for language, expected, speech in cases:
        baseline = triage(speech)
        baseline_alert = baseline.get("agent_route") in {"credential_request", "investment_offer"} or (
            baseline.get("risk_level") in {"High", "Medium"})
        session = RelaySession()
        session.handle({"type": "setup", "callSid": "CA" + "a"*32})
        answer = session.handle({"type": "prompt", "last": True, "voicePrompt": speech})
        candidate_alert = bool(session.pending) or answer.startswith((
            "This request has warning signs", "توجد إشارات تستحق الانتباه"))
        results.append((language, expected, baseline_alert, candidate_alert))

    for subset in (*dict.fromkeys(row[0] for row in results), "all"):
        rows = [row for row in results if subset == "all" or row[0] == subset]
        print(json.dumps({"subset": subset, "cases": len(rows),
                          "baseline": score([(r[1], r[2]) for r in rows]),
                          "candidate": score([(r[1], r[3]) for r in rows])}))


if __name__ == "__main__":
    main()
