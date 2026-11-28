#!/usr/bin/env python3
"""Build a raw EOS image for a banked SDX ROM slot.

The image has no CART header. The target supplies its own bank-selection
code. EOS modules are packed in standard order as 8 KiB banks and padded
to the size the installer writes.

usage: mku1mb.py out.rom [--ideplus] bank0.bin [bank1.bin ...]
"""
from pathlib import Path
import sys

BANK = 0x2000
SLOT_BANKS = 40
IDEPLUS_BANKS = 40
TAIL = 16


def build(paths, slot_banks=SLOT_BANKS, staged_banks=None):
    banks = []
    for path in paths:
        raw = Path(path).read_bytes()
        if not raw or len(raw) % BANK:
            raise ValueError(f"{path}: size {len(raw)} is not a nonzero multiple of {BANK}")
        banks.extend(raw[i:i + BANK] for i in range(0, len(raw), BANK))
    if not banks:
        raise ValueError("no bank images supplied")
    if len(banks) > slot_banks:
        raise ValueError(f"EOS uses {len(banks)} banks; image holds {slot_banks}")
    if staged_banks is not None and len(banks) > staged_banks:
        raise ValueError(f"EOS uses {len(banks)} banks; IDE Plus flasher stages {staged_banks}")
    tail = banks[0][-TAIL:]
    if any(bank[-TAIL:] != tail for bank in banks):
        raise ValueError("bank tails differ")
    erased = b"\xff" * (BANK - TAIL) + tail
    return b"".join(banks) + erased * (slot_banks - len(banks))


def main():
    if len(sys.argv) < 3:
        sys.exit(__doc__.split("usage:", 1)[1].strip())
    out, *inputs = sys.argv[1:]
    ideplus = inputs[0] == '--ideplus'
    if ideplus:
        inputs.pop(0)
    try:
        image = build(inputs, IDEPLUS_BANKS if ideplus else SLOT_BANKS,
                      staged_banks=28 if ideplus else None)
    except (OSError, ValueError) as exc:
        sys.exit(f"mku1mb: {exc}")
    Path(out).write_bytes(image)
    print(f"mku1mb: {len(image) // BANK} banks, {len(image)} bytes (raw ROM)")


if __name__ == "__main__":
    main()
