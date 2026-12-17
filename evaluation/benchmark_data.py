"""Strict input and exact-overlap checks for authored transcript benchmarks."""
import json
from pathlib import Path
import re
import sys
import unicodedata

MAX_BYTES = 2 * 1024 * 1024
MAX_ROWS = 10000
MAX_TRANSCRIPT = 1000  # RelaySession prompt limit.
FILES = ("voice_cases.json", "voice_dialect_cases.json", "voice_multilingual_extension.json")


def transcript_key(speech):
    return " ".join(unicodedata.normalize("NFKC", speech).casefold().split())


def _overlap_keys(speech):
    # Use the same token sequence as the local intent model. An empty sequence
    # is not a duplicate key: other triage rules may still distinguish numbers.
    from voice_intent import words
    tokens = tuple(words(speech))
    keys = [('text', transcript_key(speech))]
    if tokens:
        keys.append(('model_words', tokens))
    return keys


def _training_keys(training):
    return {key: "training" for examples in training.values()
            for speech in examples for key in _overlap_keys(speech)}


def _register(speech, seen, where):
    keys = _overlap_keys(speech)
    for key in keys:
        if key in seen:
            raise ValueError(f"repeated transcript or normalized overlap: {where} and {seen[key]}")
    for key in keys:
        seen[key] = where


def read_cases(path, *, training=None):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Benchmark file exceeds byte limit")
    rows = json.loads(raw.decode("utf-8"))
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError("Benchmark must contain a bounded nonempty list")
    seen = _training_keys(training) if training is not None else {}
    for index, row in enumerate(rows, 1):
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError(f"Invalid row {index}")
        language, label, speech = row
        if (not isinstance(language, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", language)
                or language == "all" or type(label) is not bool or not isinstance(speech, str)
                or not 1 <= len(speech) <= MAX_TRANSCRIPT):
            raise ValueError(f"Invalid fields in row {index}")
        if not transcript_key(speech):
            raise ValueError(f"Empty transcript in row {index}")
        _register(speech, seen, f"row {index}")
    return rows


def verify_disjoint(paths, training):
    seen = _training_keys(training)
    counts = {}
    for path in paths:
        path = Path(path)
        rows = read_cases(path)
        for index, (_, _, speech) in enumerate(rows, 1):
            _register(speech, seen, f"{path.name} row {index}")
        counts[str(path)] = len(rows)
    return counts


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from voice_intent import TRAINING
    try:
        counts = verify_disjoint([Path(__file__).with_name(name) for name in FILES], TRAINING)
    except (OSError, ValueError, RecursionError) as exc:
        raise SystemExit(f"Benchmark input gate failed: {exc}") from None
    print(json.dumps({"scope": "normalized text and model token-sequence overlap; not independent labeling or semantic leakage assurance",
                      "cases": sum(counts.values()), "files": counts}))


if __name__ == "__main__":
    main()
