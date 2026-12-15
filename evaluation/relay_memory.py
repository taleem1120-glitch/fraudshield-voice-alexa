"""Linux relay memory diagnostics; no external services or dependencies."""
import argparse
import json
from pathlib import Path
from statistics import median


def private_memory(pid, proc_root=Path('/proc')):
    """Read optional PSS/USS from smaps_rollup; missing data is not zero."""
    try:
        raw = (Path(proc_root) / str(pid) / 'smaps_rollup').read_text()
    except (FileNotFoundError, PermissionError, ProcessLookupError):
        return {'pss_kib': None, 'uss_kib': None}
    fields = {}
    for line in raw.splitlines():
        key, sep, value = line.partition(':')
        if sep and key in {'Pss', 'Private_Clean', 'Private_Dirty', 'Private_Hugetlb'}:
            parts = value.split()
            if len(parts) != 2 or parts[1] != 'kB':
                raise ValueError('unexpected smaps_rollup units')
            fields[key] = int(parts[0])
    uss = None
    if {'Private_Clean', 'Private_Dirty'} <= fields.keys():
        uss = fields['Private_Clean'] + fields['Private_Dirty'] + fields.get('Private_Hugetlb', 0)
    return {'pss_kib': fields.get('Pss'), 'uss_kib': uss}


def summarize(rows, warmup=3):
    """Describe post-batch retention, not a definitive leak/acceptance verdict."""
    if warmup < 0 or len(rows) - warmup < 3:
        raise ValueError('at least three post-warmup batches required')
    if any(r['errors'] or r['completed'] != r['requested_sessions'] for r in rows):
        raise ValueError('incomplete or failed workload')
    points = rows[warmup:]
    if len({r['requested_sessions'] for r in points}) != 1:
        raise ValueError('use a constant workload for retention analysis')
    result = {'warmup_batches': warmup, 'analyzed_batches': len(points),
              'sessions_per_batch': points[0]['requested_sessions'],
              'verdict': 'diagnostic_only', 'metrics': {}}
    for key in ('rss_kib', 'pss_kib', 'uss_kib', 'fds'):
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
    rows = [json.loads(line) for line in args.log.read_text().splitlines() if line.strip()]
    print(json.dumps(summarize(rows, args.warmup), indent=2))
