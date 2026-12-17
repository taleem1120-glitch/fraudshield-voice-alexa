"""Linux relay memory diagnostics; no external services or dependencies."""
import argparse
import json
from pathlib import Path
from statistics import median

if __package__:
    from .relay_log import read_rows, MAX_ROWS
else:
    from relay_log import read_rows, MAX_ROWS

MAX_SMAPS_CHARS = 64 * 1024
MEASUREMENTS = ('rss_kib', 'pss_kib', 'uss_kib', 'fds')


def private_memory(pid, proc_root=Path('/proc')):
    """Read optional PSS/USS from smaps_rollup; missing data is not zero."""
    if type(pid) is not int or not 1 <= pid < 2**31:
        raise ValueError('invalid process identifier')
    try:
        with (Path(proc_root) / str(pid) / 'smaps_rollup').open(encoding='utf-8') as stream:
            raw = stream.read(MAX_SMAPS_CHARS + 1)
        if len(raw) > MAX_SMAPS_CHARS:
            raise ValueError('smaps_rollup limit exceeded')
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        return {'pss_kib': None, 'uss_kib': None}
    fields = {}
    for line in raw.splitlines():
        key, sep, value = line.partition(':')
        if sep and key in {'Pss', 'Private_Clean', 'Private_Dirty', 'Private_Hugetlb'}:
            parts = value.split()
            if len(parts) != 2 or parts[1] != 'kB':
                raise ValueError('unexpected smaps_rollup units')
            if key in fields or not parts[0].isascii() or not parts[0].isdigit() or len(parts[0]) > 20:
                raise ValueError('invalid or duplicate smaps_rollup value')
            fields[key] = int(parts[0])
    uss = None
    if {'Private_Clean', 'Private_Dirty'} <= fields.keys():
        uss = fields['Private_Clean'] + fields['Private_Dirty'] + fields.get('Private_Hugetlb', 0)
    return {'pss_kib': fields.get('Pss'), 'uss_kib': uss}


def summarize(rows, warmup=3):
    """Describe post-batch retention, not a definitive leak/acceptance verdict."""
    if (not isinstance(rows, list) or len(rows) > MAX_ROWS or type(warmup) is not int
            or warmup < 0 or len(rows) - warmup < 3):
        raise ValueError('at least three post-warmup batches required within row limit')
    for r in rows:
        if (not isinstance(r, dict) or any(type(r.get(k)) is not int
                for k in ('errors', 'completed', 'requested_sessions'))
                or not 1 <= r['requested_sessions'] <= 1000 or r['errors'] != 0
                or r['completed'] != r['requested_sessions']):
            raise ValueError('incomplete or failed workload')
        after = r.get('server_after')
        if not isinstance(after, dict):
            raise ValueError('missing server measurements')
        for key in MEASUREMENTS:
            value = after.get(key)
            if value is not None and (type(value) is not int or not 0 <= value <= 2**63-1):
                raise ValueError('invalid server measurement')
    points = rows[warmup:]
    if len({r['requested_sessions'] for r in points}) != 1:
        raise ValueError('use a constant workload for retention analysis')
    result = {'warmup_batches': warmup, 'analyzed_batches': len(points),
              'sessions_per_batch': points[0]['requested_sessions'],
              'verdict': 'diagnostic_only', 'metrics': {}}
    for key in MEASUREMENTS:
        values = [r['server_after'].get(key) for r in points]
        if any(v is None for v in values):
            result['metrics'][key] = None
            continue
        changes = [b - a for a, b in zip(values, values[1:])]
        result['metrics'][key] = {'first': values[0], 'last': values[-1],
                                  'min': min(values), 'max': max(values),
                                  'net_change': values[-1] - values[0],
                                  'median_change_per_batch': median(changes)}
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('log', type=Path)
    parser.add_argument('--warmup', type=int, default=3)
    args = parser.parse_args()
    try:
        result = summarize(read_rows(args.log), args.warmup)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, allow_nan=False))
