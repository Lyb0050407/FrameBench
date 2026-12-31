"""Compare two ordered runs without hiding output changes behind a speedup."""
import argparse
import csv
import ctypes as ct
import json
import math
import sys
from pathlib import Path

FIELDS = ('mean_ms', 'p50_ms', 'p95_ms', 'p99_ms', 'max_ms')


def load(path):
    rows = {}
    with open(path, encoding='utf-8-sig', newline='') as f:
        reader = csv.DictReader(f, strict=True)
        required = {'round', 'index', 'name', 'total', 'sha'}
        names = reader.fieldnames or []
        if not required.issubset(names) or len(names) != len(set(names)):
            raise ValueError(f'{path}: expected unique headers including {sorted(required)}')
        for row in reader:
            if None in row or any(not (row[k] or '').strip() for k in required):
                raise ValueError(f'{path}:{reader.line_num}: malformed row')
            key = int(row['round']), int(row['index'])
            ms = float(row['total'])
            if key in rows or min(key) < 0 or not 0 < ms <= 86400000:
                raise ValueError(f'{path}:{reader.line_num}: duplicate, bad key or invalid latency')
            rows[key] = (row['name'], row['sha'], ms)
    if not rows:
        raise ValueError('empty input')
    return rows


def native_stats():
    filename = 'framebench.dll' if sys.platform == 'win32' else 'libframebench.so'
    lib = ct.CDLL(str(Path(__file__).resolve().parent / 'build' / filename))
    fn = lib.fb_stats
    ptr = ct.POINTER(ct.c_double)
    fn.argtypes = (ptr, ct.c_uint, ptr)
    fn.restype = ct.c_int

    def run(values):
        if len(values) >= 2**32:
            raise ValueError('too many samples')
        data = (ct.c_double * len(values))(*values)
        out = (ct.c_double * 5)()
        if fn(data, len(values), out):
            raise ValueError('native statistics rejected input')
        return list(out)
    return run


def reference(values):
    v = sorted(values)
    def quantile(p):
        x = (len(v) - 1) * p
        a, b = v[int(x)], v[math.ceil(x)]
        return a + (b - a) * (x - int(x))
    return [math.fsum(v) / len(v), quantile(.5), quantile(.95), quantile(.99), v[-1]]


def compare(base, candidate, warmup=0, stats=reference):
    if warmup < 0 or not base or base.keys() != candidate.keys():
        raise ValueError('invalid warmup or different frame keys')
    kept, excluded, mismatches = [], 0, []
    last_round, position = None, 0
    for key in sorted(base):
        if base[key][0] != candidate[key][0]:
            raise ValueError(f'different frame names at {key}')
        if key[0] != last_round:
            if last_round is not None and position <= warmup:
                raise ValueError('warmup removes an entire round')
            last_round, position = key[0], 0
        position += 1
        if position <= warmup:
            excluded += 1
            continue
        kept.append(key)
        if base[key][1] != candidate[key][1]:
            mismatches.append(key)
    if position <= warmup:
        raise ValueError('warmup removes an entire round')

    def summarize(rows, keys):
        times = [rows[k][2] for k in keys]
        result = dict(zip(FIELDS, stats(times)))
        slow = max(keys, key=lambda k: rows[k][2])
        result['slowest'] = dict(round=slow[0], index=slow[1], frame=rows[slow][0])
        result['pipeline_fps'] = 1000 / result['mean_ms']
        return result

    groups = {}
    for key in kept:
        groups.setdefault(key[0], []).append(key)
    rounds = [dict(round=r, samples=len(keys), baseline=summarize(base, keys),
                   candidate=summarize(candidate, keys)) for r, keys in groups.items()]
    return dict(rounds=rounds, samples=len(kept), excluded=excluded, mismatches=len(mismatches),
                first_mismatches=mismatches[:5], baseline=summarize(base, kept),
                candidate=summarize(candidate, kept))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('baseline')
    p.add_argument('candidate')
    p.add_argument('--warmup', type=int, default=0, help='skip N frames per round')
    p.add_argument('--native', action='store_true', help='use compiled C99 library')
    args = p.parse_args()
    try:
        result = compare(load(args.baseline), load(args.candidate), args.warmup,
                         native_stats() if args.native else reference)
    except (OSError, ValueError, csv.Error, AttributeError) as e:
        print(f'framebench: {e}', file=sys.stderr)
        return 2
    result['engine'] = 'c99' if args.native else 'python'
    print(json.dumps(result, indent=2, allow_nan=False))
    return int(result['mismatches'] != 0)


if __name__ == '__main__':
    sys.exit(main())
