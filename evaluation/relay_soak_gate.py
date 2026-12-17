"""Bounded acceptance for repeated local synthetic relay batches, not a leak proof."""
import argparse
import json
from pathlib import Path

if __package__:
    from .relay_log import read_rows, MAX_ROWS
else:
    from relay_log import read_rows, MAX_ROWS


def assess(rows, sessions, elapsed_seconds, minimum_seconds, *, warmup=10,
           tail_batches=100, max_growth_kib=8192, max_tail_span_kib=1024):
    if (type(sessions) is not int or not 1 <= sessions <= 1000 or
            type(minimum_seconds) is not int or minimum_seconds < 1 or
            type(warmup) is not int or warmup < 0 or type(tail_batches) is not int or tail_batches < 2 or
            type(max_growth_kib) is not int or max_growth_kib < 0 or
            type(max_tail_span_kib) is not int or max_tail_span_kib < 0):
        raise ValueError('invalid acceptance policy')
    if type(elapsed_seconds) not in (int, float) or not minimum_seconds <= elapsed_seconds <= 2**53-1:
        raise ValueError('insufficient or invalid declared elapsed time')
    if not isinstance(rows, list) or not warmup + tail_batches <= len(rows) <= MAX_ROWS:
        raise ValueError('insufficient or excessive batches')
    uss, fds = [], []
    for row in rows:
        if not isinstance(row, dict) or 'python_profile' in row:
            raise ValueError('unprofiled workload required')
        for key, expected in [('requested_sessions', sessions), ('concurrent_sessions', sessions), ('completed', sessions), ('errors', 0)]:
            if type(row.get(key)) is not int or row[key] != expected:
                raise ValueError('incomplete or invalid workload')
        after = row.get('server_after')
        if not isinstance(after, dict):
            raise ValueError('missing server measurements')
        for key, target in [('uss_kib', uss), ('fds', fds)]:
            value = after.get(key)
            if type(value) is not int or not 1 <= value <= 2**63-1:
                raise ValueError('invalid server measurement')
            target.append(value)
    points = uss[warmup:]
    tail = points[-tail_batches:]
    growth = max(points) - points[0]
    span = max(tail) - min(tail)
    failures = []
    if growth > max_growth_kib:
        failures.append('post_warmup_peak_growth')
    if span > max_tail_span_kib:
        failures.append('tail_memory_span')
    if len(set(fds[warmup:])) != 1:
        failures.append('post_warmup_fd_variation')
    return {'passed': not failures, 'failures': failures, 'scope': 'repeated_local_synthetic_batches_only',
            'elapsed_seconds': elapsed_seconds, 'elapsed_time_source': 'caller_supplied',
            'independent_measurements_verified': False, 'batches': len(rows), 'completed_sessions': len(rows)*sessions,
            'post_warmup_peak_growth_kib': growth, 'tail_span_kib': span, 'tail_batches': tail_batches,
            'last_uss_kib': uss[-1], 'post_warmup_fd_min': min(fds[warmup:]), 'post_warmup_fd_max': max(fds[warmup:]),
            'policy': {'warmup_batches': warmup, 'minimum_seconds': minimum_seconds,
                       'max_growth_kib': max_growth_kib, 'max_tail_span_kib': max_tail_span_kib}}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--sessions', type=int, required=True)
    parser.add_argument('--elapsed-seconds', type=int, required=True)
    parser.add_argument('--minimum-seconds', type=int, required=True)
    args = parser.parse_args()
    try:
        result = assess(read_rows(args.log), args.sessions, args.elapsed_seconds, args.minimum_seconds)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
    raise SystemExit(0 if result['passed'] else 1)
