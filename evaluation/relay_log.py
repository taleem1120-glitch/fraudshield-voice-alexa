"""Bounded, unambiguous JSONL input for local relay measurements."""
import json
import math
from pathlib import Path

MAX_LOG_BYTES = 64 * 1024 * 1024
MAX_LINE_BYTES = 1024 * 1024
MAX_ROWS = 100000


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError('duplicate measurement field')
        result[key] = value
    return result


def _reject_constant(token):
    raise ValueError('nonfinite measurement number')


def _finite_float(token):
    value = float(token)
    if not math.isfinite(value):
        raise ValueError('nonfinite measurement number')
    return value


def read_rows(path):
    rows = []
    total = 0
    with Path(path).open('rb') as stream:
        while True:
            line = stream.readline(min(MAX_LINE_BYTES, MAX_LOG_BYTES - total) + 1)
            if not line:
                break
            total += len(line)
            if total > MAX_LOG_BYTES or len(line) > MAX_LINE_BYTES:
                raise ValueError('measurement log byte limit exceeded')
            if not line.strip():
                continue
            if len(rows) >= MAX_ROWS:
                raise ValueError('measurement log row limit exceeded')
            try:
                row = json.loads(line.decode('utf-8'), object_pairs_hook=_unique_object,
                                 parse_constant=_reject_constant, parse_float=_finite_float)
            except (UnicodeError, RecursionError) as exc:
                raise ValueError('invalid measurement JSON') from exc
            if not isinstance(row, dict):
                raise ValueError('measurement row must be an object')
            rows.append(row)
    return rows
