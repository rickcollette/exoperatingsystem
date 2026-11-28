#!/usr/bin/env python3
"""Benchmarks: EOS on its native EOSFS against SDX 4.50 on SDFS in Altirra.
Frames (RTCLOK,
tests/eos/TCK.COM) for four jobs on a 720 KB disk (2880 x 256):

  copy    CP (EOS) or COPY (SDX) of a 40 KB file
  dir     DIR of a directory of 60 files (to NUL:)
  seek    120 seeks (FSEEK + 1 byte FREAD) in a 300 KB file (SKT.COM)
  open    TYPE of the last 3 files of a 300-file directory

PFTEST (the Toolkit's PRINTF benchmark, build/tkx) runs on its own on
both systems ("pftest-eos", "pftest-sdx"): its six tests and their average
as it prints them (its own frame counts: shorter is faster).

Two timings: "fs" with Altirra's generic drive and no rotation timing
(both systems use its XF551 commands, bytes as fast as they are handled:
what is left is the DOS's own work and its SIO driver's) and "drive" (no SIO patch, accurate
disk timing: what a real drive gives; SDX and EOS both ask the drive for
its Ultra Speed rate and use it). Results: build/bench.json; tools/benchmd.py writes
docs/BENCHMARKS.md and its charts.

usage: bench.py [run ...]   (see --help for run names; one worker: EMU_WORKER)
"""
import argparse
import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import emu  # noqa: E402
import sdfs  # noqa: E402

JOBS = ['copy', 'dir', 'seek', 'open']
RUNS = {                      # system, accurate drive timing, memory
    'eosfs-fs': ('eos', False, '64K'),
    'sdx-fs': ('sdx', False, '64K'),
    'eosfs-drive': ('eos', True, '64K'),
    'sdx-drive': ('sdx', True, '64K'),
    # 320K: EOS's second-level cache (E1) in one of its banks
    'eosfs-fs-320K': ('eos', False, '320K'),
    'eosfs-drive-320K': ('eos', True, '320K'),
}
OUT = emu.BUILD / 'bench.json'
PFTEST = emu.BUILD / 'tkx' / 'DRIVERS' / 'TURBOBRD' / 'EXT816' / 'PFTEST.COM'
PF_TESTS = ['Simple text', 'Substring s', 'Substring p', '8/16/24-bit', '32-bit long',
            'Hex strings']


def boot_environment(system, real=False):
    os.environ.update(EOS_EOSFS='1' if system == 'eos' else '',
                      EOS_DISKEMU='usdoubler' if real else '',
                      EMU_REAL='1' if real else '', EOS_REAL='', EOS_FRESH='1')
    import importlib
    import eos_test as t
    return importlib.reload(t)


def pftest(system):
    t = boot_environment(system)
    t.OUT.mkdir(parents=True, exist_ok=True)
    if not PFTEST.is_file():
        return {'error': 'PFTEST.COM is missing. Run make tkx to extract it.'}
    files = {'PFTEST.COM': PFTEST.read_bytes()}
    if system == 'sdx':
        lines = t.sdx_lines('bench-pftest-sdx', files, ['PFTEST'], timeout=300)
    else:
        lines = t.our_lines('bench-pftest-eos', files, ['PFTEST'], timeout=300)
    out = {}
    for x in lines or []:
        m = re.match(r'\s*([^:]+): (\d+(?:\.\d+)?)', x)
        if m and (m.group(1) in PF_TESTS or m.group(1) == 'Average'):
            out[m.group(1)] = float(m.group(2))
    return out if len(out) == len(PF_TESTS) + 1 else {'error': (lines or ['no result'])[-9:]}


def frames(lines):
    ts = []
    for x in lines or []:
        m = re.search(r't (\d+) (\d+) (\d+)$', x)
        if m:
            a, b, c = map(int, m.groups())
            ts.append(a * 65536 + b * 256 + c)
    return [(end - start) & 0xFFFFFF for start, end in zip(ts, ts[1:])]


def measure(name, system, real, memsize='64K', us=False, timeout=900):
    t = boot_environment(system, real)
    t.OUT.mkdir(parents=True, exist_ok=True)
    data = bytes(range(256)) * 160
    files = {'TCK.COM': t.ours('TCK.COM'), 'BIG.DAT': data,
             'HUGE/BIG.DAT': bytes(range(256)) * 1200}
    files['skt.com' if system == 'eos' else 'SKT.COM'] = t.ours('SKT.COM')
    for i in range(60):
        files['D/F%02d.TXT' % i] = b'x'
    for i in range(300):
        files['MANY/F%03d.TXT' % i] = emu.atascii(['entry-%03d' % i])
    if system == 'eos':
        copy, directory, seek, root, sep = 'CP', 'D/', 'D1:/skt.com', '/', '/'
    else:
        copy, directory, seek, root, sep = 'COPY', 'D>', '>SKT', '..', '>'
    # Abort the batch on command errors, including DIR's redirected output.
    cmds = ['ERROR ON'] + (['SIOSET 1 US'] if us else []) + [
        'TCK', copy + ' BIG.DAT BIG2.DAT', 'TCK', 'DIR ' + directory + ' >>NUL:',
        'TCK', 'CD HUGE', seek, 'CD ' + root, 'TCK',
        *['TYPE MANY%sF%03d.TXT' % (sep, i) for i in (299, 298, 297)], 'TCK']
    if system == 'sdx':
        lines = t.sdx_lines(name, files, cmds, geo=(2880, 256), timeout=timeout,
                            memsize=memsize)
        atr = t.OUT / (name + '-sdx.atr')
    else:
        lines = t.our_lines(name, files, cmds, geo=(2880, 256), timeout=timeout, memsize=memsize)
        atr = t.OUT / (name + '.atr')
    f = frames(lines)
    markers = ['done', 'entry-299', 'entry-298', 'entry-297']
    if (len(f) != len(JOBS) or any(n <= 0 for n in f)
            or [line for line in (lines or []) if line in markers] != markers):
        return {'error': 'incomplete benchmark output', 'screen': (lines or [])[-12:]}
    try:
        tree, errors, _ = t.disk_tree(atr)
    except (OSError, sdfs.SdfsError) as exc:
        return {'error': 'could not check the benchmark disk', 'details': str(exc)}
    if errors:
        return {'error': 'filesystem check failed', 'details': errors[:4]}
    if any(tree.get(path, (0, None))[1] != data for path in ('/BIG.DAT', '/BIG2.DAT')):
        return {'error': 'copy did not preserve the source and produce a byte-identical destination'}
    return dict(zip(JOBS, f))


def run(name):
    if name.startswith('pftest-'):
        return pftest(name[7:])
    return measure('bench-' + name, *RUNS[name])


def main():
    available = list(RUNS) + ['pftest-eos', 'pftest-sdx']
    parser = argparse.ArgumentParser(description='Run the EOS and SDX benchmarks.')
    parser.add_argument('runs', metavar='run', nargs='*', help='one or more of ' + ', '.join(available))
    args = parser.parse_args()
    for name in args.runs:
        if name not in available:
            parser.error('unknown run %r' % name)
    emu.ensure_display()
    res = json.loads(OUT.read_text()) if OUT.exists() else {}
    failed = False
    for name in args.runs or available:
        res[name] = run(name)
        failed |= 'error' in res[name]
        print(name, res[name], flush=True)
        OUT.write_text(json.dumps(res, indent=1))
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
