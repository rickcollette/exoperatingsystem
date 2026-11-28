#!/usr/bin/env python3
"""Package the IDE Plus updater on a SpartaDOS-readable ATR."""
import shutil
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

import atrtool


def main():
    output, rom, updater = map(Path, sys.argv[1:])
    with TemporaryDirectory() as stage:
        tree = Path(stage)
        shutil.copyfile(rom, tree / 'EOSIDE.ROM')
        shutil.copyfile(updater, tree / 'IDEFLSH.COM')
        # SDX uses D1:CONFIG.SYS on a cold boot. Keep extended banks free
        # for staging the update before it erases the old running DOS.
        (tree / 'CONFIG.SYS').write_bytes(b'USE OSRAM\x9bDEVICE SPARTA\x9bDEVICE SIO\x9b')
        atrtool.create(output, tree, ['CONFIG.SYS', 'EOSIDE.ROM', 'IDEFLSH.COM'],
                       sectors=2880, sector_size=128, volume='EOSIDE')


if __name__ == '__main__':
    main()
