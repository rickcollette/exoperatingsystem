# EOS benchmarks: EOSFS against SDX's SDFS

EOS on EOSFS and SpartaDOS X 4.50 on SDFS run the same workloads and file
payloads on disks with 2,880 sectors of 256 bytes. Altirra runs at NTSC
timing. Times are frames (1/60 s) between two readings of
the frame counter (tests/eos/TCK.COM); shorter is faster. The charts show each
time against SDX's for the same job. Made by `tools/bench.py` (the runs, to
build/bench.json) and `tools/benchmd.py` (this page).

The jobs:

- **Copy**: EOS CP or SDX COPY of a 40 KiB file to a new file on the same drive.
  The filesystems choose their own sector placement, which affects accurate-drive timings.
- **DIR**: the listing of a directory of 60 files (to NUL:).
- **Seek**: 120 seeks to positions spread over a 300 KB file, one byte read at
  each (tests/eos/SKT.COM, with its loading): positioning inside a big file.
- **Open**: TYPE of the last 3 files of a directory of 300 files: finding a
  name in a big directory.
- **PRINTF**: the Toolkit's PFTEST, the library's PRINTF to the screen
  (its own timing; section PRINTF).

## The DOS's own time

Altirra's standard drive, with no rotation timing: it takes the XF551's
high speed commands, so both systems use them (SDX's SIO.SYS and EOS
try them when a drive does not answer the Ultra Speed question) and the
drive answers at once and takes or sends bytes as fast as the computer
handles them. What is measured is the DOS itself (its code, its cache
and its look-ups) and how fast its SIO driver moves the bytes.

![the DOS's own time](bench/fs.svg)

| job | SDX 4.50, SDFS | EOS, EOSFS | EOS, EOSFS vs SDX |
|---|---|---|---|
| Copy a 40 KB file | 720 | 563 | 1.3x |
| List 60 files (DIR) | 323 | 198 | 1.6x |
| 120 seeks in a 300 KB file | 806 | 237 | 3.4x |
| Open 3 files of 300 | 379 | 188 | 2.0x |

## With a real drive's timing

Without the SIO patch and with accurate disk timing, the drive's rotation
and the serial transfers count, as on a real machine. Both systems ask the
US Doubler for its Ultra Speed rate (`?`) and use it.

![drive time](bench/drive.svg)

| job | SDX 4.50, SDFS | EOS, EOSFS | EOS, EOSFS vs SDX |
|---|---|---|---|
| Copy a 40 KB file | 6030 | 4757 | 1.3x |
| List 60 files (DIR) | 986 | 549 | 1.8x |
| 120 seeks in a 300 KB file | 12734 | 4257 | 3.0x |
| Open 3 files of 300 | 2235 | 1823 | 1.2x |

## With extended memory: the second-level cache

On a machine with more than 128K, EOS keeps a second-level sector cache
in one 16 KB bank (docs/EOSFS.md 6): sectors its cache drops are kept
there, a later miss is a memory copy instead of a disk read. The same
jobs, EOS on EOSFS, on 64K and on 320K (RAMBO):

| job | 64K, Altirra's drive | 320K | 64K, real drive timing | 320K |
|---|---|---|---|---|
| Copy a 40 KB file | 563 | 581 | 4757 | 4696 |
| List 60 files (DIR) | 198 | 199 | 549 | 497 |
| 120 seeks in a 300 KB file | 237 | 300 | 4257 | 4258 |
| Open 3 files of 300 | 188 | 193 | 1823 | 1660 |

Directories and big directories gain most; a copy streams past it (sectors
read or written to their end are not kept); random seeks cost a little: the
partly read data sectors are copied into the bank and seldom read again.

## PRINTF

PFTEST, the PRINTF benchmark on the SDX Toolkit disk, prints lines through
the library's PRINTF in six ways (plain and inverse text, %s and %p
substrings, 8/16/24-bit and 32-bit numbers, hex) and times each test with
the frame counter. The numbers are the ones it prints (its own count,
shorter is faster; the percentages it prints after them compare with
its own reference and are left out). The screen output is part of
each time.

![PRINTF](bench/printf.svg)

| test | SDX 4.50 | EOS | EOS vs SDX |
|---|---|---|---|
| Simple text | 777 | 402 | 1.93x |
| Substring s | 799 | 398 | 2.01x |
| Substring p | 800 | 398 | 2.01x |
| 8/16/24-bit | 1203 | 926 | 1.30x |
| 32-bit long | 1356 | 928 | 1.46x |
| Hex strings | 856 | 451 | 1.90x |
| Average | 965.167 | 583.833 | 1.65x |

## Every benchmark

EOS (on EOSFS) against SDX in every job, with both timings, and PRINTF.

![every benchmark](bench/summary.svg)

All the runs, in frames (1/60 s; seconds in brackets):

| job | timing | SDX 4.50, SDFS | EOS, EOSFS |
|---|---|---|---|
| Copy a 40 KB file | DOS only | 720 (12.0 s) | 563 (9.4 s) |
| List 60 files (DIR) | DOS only | 323 (5.4 s) | 198 (3.3 s) |
| 120 seeks in a 300 KB file | DOS only | 806 (13.4 s) | 237 (4.0 s) |
| Open 3 files of 300 | DOS only | 379 (6.3 s) | 188 (3.1 s) |
| Copy a 40 KB file | drive | 6030 (100.5 s) | 4757 (79.3 s) |
| List 60 files (DIR) | drive | 986 (16.4 s) | 549 (9.2 s) |
| 120 seeks in a 300 KB file | drive | 12734 (212.2 s) | 4257 (71.0 s) |
| Open 3 files of 300 | drive | 2235 (37.2 s) | 1823 (30.4 s) |

The runs' raw results are in build/bench.json (tools/bench.py).

## Why

- CP requests a temporary 32 KiB buffer so a same-drive copy can read and
  write longer runs of sectors before switching between source and destination.
  It falls back to 16, 4 or 1 KiB, then 256 bytes when memory is tight.
- EOS keeps seven sector buffers in its primary cache and defers dirty
  writes until a file closes or the cache needs a buffer.
- EOSFS keeps a file as extents (runs of sectors), so positioning is
  arithmetic on the extent list instead of a walk through SDFS's sector maps.
- EOSFS's 44-byte records make the 300-file directory span 52 sectors,
  against 28 sectors for SDFS's 23-byte records. Exact opens in large
  directories check near the previous match, then scan from the beginning
  if needed. A disk-command trace counted 56 EOS directory reads across
  the three nearby late opens, down from 150 before the hint; SDX read 82.
- With a real drive, the disk's rotation and the serial transfers take most
  of the time, so the differences are smaller.
- EOS keeps a disk's cached sectors from one command to the next while the
  disk stays the same (its sequence number and random id), and when the cache
  needs a changed buffer, it writes it together with the changed sectors
  right after it, in one pass of the disk.
- A file's data sector, once read or written to its end, is the first to
  leave the cache. A copy streams through one or two buffers while the
  bitmap, the extent lists and the directories stay, so the head does not
  go back and forth across the disk for them.
- A whole new sector goes to the disk straight from the program's buffer,
  and with Ultra Speed the cache's sectors go to and from the drive without
  a copy through main memory: EOS is ready for the next sector before the
  disk has turned past it, also at a track change.
- Both systems ask the drive for its Ultra Speed rate on first use; EOS
  then does its transfers with its own polled SIO at that rate.
- PRINTF keeps what it prints and writes it 16 characters at a time: one
  call through the kernel and CIO for each 16 characters instead of one for
  each character. DIR and other commands print through it as well.
