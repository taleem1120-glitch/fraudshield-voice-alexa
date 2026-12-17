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


def wilson_interval(successes, size, *, rounded=True):
    if not size:
        return None
    z = 1.959963984540054
    rate = successes / size
    denominator = 1 + z * z / size
    center = (rate + z * z / (2 * size)) / denominator
    radius = z * sqrt(rate * (1 - rate) / size + z * z / (4 * size * size)) / denominator
    bounds = [max(0, center - radius), min(1, center + radius)]
    return [round(value, 6) for value in bounds] if rounded else bounds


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


def nonnegative_int(value):
    number = int(value)
    if number < 0:
        raise argparse.ArgumentTypeError("expected a nonnegative integer")
    return number


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("cases", nargs="?", type=Path, default=Path(__file__).with_name("voice_cases.json"))
parser.add_argument("--max-false-positives", type=nonnegative_int)
parser.add_argument("--max-false-negatives", type=nonnegative_int)
parser.add_argument("--generalization-gate", action="store_true",
                    help="Require Wilson 95%% recall lower bound >= 0.95 and FPR upper bound <= 0.05 for each subset and all cases")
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

candidate_by_subset = {}
for subset in (*dict.fromkeys(row[0] for row in results), "all"):
    rows = [row for row in results if subset == "all" or row[0] == subset]
    candidate_by_subset[subset] = score([(r[1], r[3]) for r in rows])
    print(json.dumps({"subset": subset, "cases": len(rows),
                      "baseline": score([(r[1], r[2]) for r in rows]),
                      "candidate": candidate_by_subset[subset]}))

totals = candidate_by_subset["all"]
failures = [
    f"{label}: observed {totals[key]}, maximum {limit}"
    for key, label, limit in (
        ("fp", "false positives", args.max_false_positives),
        ("fn", "false negatives", args.max_false_negatives),
    )
    if limit is not None and totals[key] > limit
]
if args.generalization_gate:
    for subset, metrics in candidate_by_subset.items():
        recall = wilson_interval(metrics["tp"], metrics["tp"] + metrics["fn"], rounded=False)
        fpr = wilson_interval(metrics["fp"], metrics["fp"] + metrics["tn"], rounded=False)
        if recall is None or recall[0] < 0.95:
            failures.append(f"{subset}: recall 95% lower bound: {recall}, required >= 0.95")
        if fpr is None or fpr[1] > 0.05:
            failures.append(f"{subset}: false-positive 95% upper bound: {fpr}, required <= 0.05")
if failures:
    sys.exit("Transcript regression gate failed: " + "; ".join(failures))
