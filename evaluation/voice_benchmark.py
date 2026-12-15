"""Compare alert behavior on separate authored transcript probes, not field data."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentic import triage
from twilio_relay import RelaySession


def score(rows):
    tp = sum(expected and actual for expected, actual in rows)
    fp = sum(not expected and actual for expected, actual in rows)
    fn = sum(expected and not actual for expected, actual in rows)
    tn = sum(not expected and not actual for expected, actual in rows)
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/(tp+fn), f1=2*tp/(2*tp+fp+fn),
                fpr=fp/(fp+tn), fnr=fn/(fn+tp))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("cases", nargs="?", type=Path, default=Path(__file__).with_name("voice_cases.json"))
parser.add_argument("--max-false-positives", type=int)
parser.add_argument("--max-false-negatives", type=int)
args = parser.parse_args()
cases = json.loads(args.cases.read_text())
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

totals = score([(row[1], row[3]) for row in results])
failures = [
    f"{label}: observed {totals[key]}, maximum {limit}"
    for key, label, limit in (
        ("fp", "false positives", args.max_false_positives),
        ("fn", "false negatives", args.max_false_negatives),
    )
    if limit is not None and totals[key] > limit
]
if failures:
    sys.exit("Transcript regression gate failed: " + "; ".join(failures))
