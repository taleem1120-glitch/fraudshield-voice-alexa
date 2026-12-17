"""Compare alert behavior on separate authored transcript probes, not field data."""
import argparse
import json
from math import sqrt
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from agentic import triage
from twilio_relay import RelaySession
from evaluation.benchmark_data import read_cases
from voice_intent import TRAINING


def wilson_interval(successes, size):
    if not size:
        return None
    z = 1.959963984540054
    rate = successes / size
    denominator = 1 + z * z / size
    center = (rate + z * z / (2 * size)) / denominator
    radius = z * sqrt(rate * (1 - rate) / size + z * z / (4 * size * size)) / denominator
    return [round(max(0, center - radius), 6), round(min(1, center + radius), 6)]


def score(rows):
    tp = sum(expected and actual for expected, actual in rows)
    fp = sum(not expected and actual for expected, actual in rows)
    fn = sum(expected and not actual for expected, actual in rows)
    tn = sum(not expected and not actual for expected, actual in rows)
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, precision=tp/(tp+fp) if tp+fp else None,
                recall=tp/(tp+fn) if tp+fn else None,
                f1=2*tp/(2*tp+fp+fn) if 2*tp+fp+fn else None,
                fpr=fp/(fp+tn) if fp+tn else None, fnr=fn/(fn+tp) if fn+tp else None,
                wilson_95=dict(precision=wilson_interval(tp, tp+fp),
                               recall=wilson_interval(tp, tp+fn),
                               fpr=wilson_interval(fp, fp+tn)))


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("cases", nargs="?", type=Path, default=Path(__file__).with_name("voice_cases.json"))
parser.add_argument("--max-false-positives", type=int)
parser.add_argument("--max-false-negatives", type=int)
parser.add_argument("--generalization-gate", action="store_true",
                    help="Require Wilson 95%% recall lower bound >= 0.95 and FPR upper bound <= 0.05")
args = parser.parse_args()
try:
    cases = read_cases(args.cases, training=TRAINING)
except (OSError, ValueError, RecursionError) as exc:
    parser.error(str(exc))
results = []
for language, expected, speech in cases:
    baseline = triage(speech)
    baseline_alert = baseline.get("agent_route") in {"credential_request", "investment_offer"} or (
        baseline.get("risk_level") in {"High", "Medium"})
    session = RelaySession()
    session.handle({"type": "setup", "callSid": "CA" + "a"*32})
    answer = session.handle({"type": "prompt", "last": True, "voicePrompt": speech})
    if isinstance(answer, str):
        candidate_alert = bool(session.pending) or answer.startswith((
            "This request has warning signs", "توجد إشارات تستحق الانتباه"))
    elif answer == {"type": "end", "handoffData": "{}"} and not session.pending:
        candidate_alert = False
    else:
        parser.error("Unexpected relay benchmark response")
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
if args.generalization_gate:
    intervals = totals["wilson_95"]
    recall, fpr = intervals["recall"], intervals["fpr"]
    if recall is None or recall[0] < 0.95:
        failures.append(f"recall 95% lower bound: {recall}, required >= 0.95")
    if fpr is None or fpr[1] > 0.05:
        failures.append(f"false-positive 95% upper bound: {fpr}, required <= 0.05")
if failures:
    sys.exit("Transcript regression gate failed: " + "; ".join(failures))
