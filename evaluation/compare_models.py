"""Compare local feature representations with identical training and abstention."""
import json
from pathlib import Path
import sys

# The benchmark functions are kept importable without running either probe set.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from voice_intent import MODEL, TRAINING, IntentModel, words
from evaluation.benchmark_data import read_cases


def grams(text):
    result = []
    for token in words(text):
        token = "^" + token + "$"
        for size in (3, 4):
            result.extend(token[i:i + size] for i in range(len(token) - size + 1))
    return result


cases = read_cases(Path(__file__).with_name("voice_dialect_cases.json"))
for name, model in [("word_nb", MODEL), ("character_3_4_nb", IntentModel(TRAINING, grams))]:
    outcomes = [(label, model.predict(text)) for _, label, text in cases]
    positives = {"credential_request", "investment_offer"}
    tp = sum(label and guess in positives for label, guess in outcomes)
    fp = sum(not label and guess in positives for label, guess in outcomes)
    fn = sum(label and guess not in positives for label, guess in outcomes)
    print(json.dumps({"model": name, "cases": len(outcomes), "tp": tp, "fp": fp, "fn": fn,
                      "tn": len(outcomes) - tp - fp - fn,
                      "abstained": sum(guess is None for _, guess in outcomes),
                      "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else 0}))
