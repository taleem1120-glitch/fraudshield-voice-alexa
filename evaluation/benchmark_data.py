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


def read_cases(path):
    with Path(path).open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise ValueError("Benchmark file exceeds byte limit")
    rows = json.loads(raw.decode("utf-8"))
    if not isinstance(rows, list) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError("Benchmark must contain a bounded nonempty list")
    seen = set()
    for index, row in enumerate(rows, 1):
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError(f"Invalid row {index}")
        language, label, speech = row
        if (not isinstance(language, str) or not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", language)
                or language == "all" or type(label) is not bool or not isinstance(speech, str)
                or not 1 <= len(speech) <= MAX_TRANSCRIPT):
            raise ValueError(f"Invalid fields in row {index}")
        key = transcript_key(speech)
        if not key or key in seen:
            raise ValueError(f"Empty or repeated transcript in row {index}")
        seen.add(key)
    return rows


def verify_disjoint(paths, training):
    seen = {transcript_key(speech): "training" for examples in training.values() for speech in examples}
    counts = {}
    for path in paths:
        path = Path(path)
        rows = read_cases(path)
        for index, (_, _, speech) in enumerate(rows, 1):
            key = transcript_key(speech)
            if key in seen:
                raise ValueError(f"Exact normalized overlap: {path.name} row {index} and {seen[key]}")
            seen[key] = f"{path.name} row {index}"
        counts[str(path)] = len(rows)
    return counts


def main():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from voice_intent import TRAINING
    try:
        counts = verify_disjoint([Path(__file__).with_name(name) for name in FILES], TRAINING)
    except (OSError, ValueError, RecursionError) as exc:
        raise SystemExit(f"Benchmark input gate failed: {exc}") from None
    print(json.dumps({"scope": "exact normalized overlap only; not independent labeling or semantic leakage assurance",
                      "cases": sum(counts.values()), "files": counts}))


if __name__ == "__main__":
    main()
