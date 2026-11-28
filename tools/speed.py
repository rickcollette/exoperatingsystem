#!/usr/bin/env python3
"""Run the four validated file benchmarks and print their frame counts.

usage: speed.py [eos|sdx] [patch|real] [us]   (one worker: EMU_WORKER)
  us: issue SIOSET 1 US on EOS before timing
"""
import argparse
import sys

import bench
import emu


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('system', choices=('eos', 'sdx'), nargs='?', default='eos')
    parser.add_argument('timing', choices=('patch', 'real'), nargs='?', default='patch')
    parser.add_argument('sio', choices=('us',), nargs='?')
    args = parser.parse_args()
    if args.sio and args.system != 'eos':
        parser.error('us is available for EOS only')
    emu.ensure_display()
    result = bench.measure('speed-' + args.system, args.system, args.timing == 'real',
                           us=args.sio == 'us', timeout=600)
    if 'error' in result:
        print(result, file=sys.stderr)
        return 1
    print('%s %s copy %d frames, dir %d frames, 120 seeks %d frames, 3 opens in 300 files %d frames'
          % (args.system, args.timing, *(result[job] for job in bench.JOBS)))
    return 0


if __name__ == '__main__':
    sys.exit(main())
