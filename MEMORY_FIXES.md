# EOS RAM Reductions

## Resident foreign filesystem pass

The native SDFS, Atari DOS 2 and MyDOS backends now live in cartridge banks.
Removing the 128-byte duplicate alias filespec buffer freed main RAM for
their shared state; the alias retry now normalizes into the existing page-6
path buffer. With the backend state included, fixed `MEMLO` is `$1755` on
AtariMax and remains below the `$17C9` size gate by 116 bytes. The cold
prompt is `$1855` on 64K and `$1755` on the tested 320K configuration.
The seven-sector cache is unchanged. The measurements below record the
earlier RAM reduction pass before the foreign backends were added.

## Applied results

| Measurement | Before this pass | After this pass | Main-RAM gain |
| --- | ---: | ---: | ---: |
| Standard fixed kernel `MEMLO` | `$1702` | `$161E` | 228 bytes |
| Cold prompt, 64K or 128K | `$1803` | `$171E` | 229 bytes |
| Cold prompt, 320K with L2 | `$1803` | `$161E` | 485 bytes |
| Explicit DOSKEY history allocation | A second 256-byte history | Reuses the active history | 256 bytes |
| Stock RUNEXT associations | 528 bytes above `MEMLO` | 0 bytes | 528 bytes |

DOSKEY still allocates its continuation buffer and optional aliases. Custom
RUNEXT files still use RAM. On banked machines, warm reset preserves history
when the L2 assignment stays the same, and a different L2 bank starts with
empty history.

The initialized standard kernel ends at `KEND=$1112`. Fixed `MEMLO` is
`$161E` on AtariMax, U1MB, and SIC!, `$1620` on IDE Plus, and `$1637`
on SIDE, SIDE2, SIDE3, and MyIDE II. The standard build has 427 bytes
to its fixed-main-RAM size gate. The tracked under-ROM workspace now ends
at `$C745`, with 98 bytes to the size gate and 187 bytes before the first
cache buffer. It grew by 65 bytes after moving in the arithmetic
scratch and 80 bytes of loader tables. The loader's 64-byte read buffer
stays in main RAM. Outside the tracked workspace, the BW-DOS and
directory-header changes recover another 230 bytes.

All cartridge variants built and the standard build passed the
resident-size check. The EOSFS suite passed 56 cases, and the added
maximum-length BW-DOS raw-directory case passed separately.
Additional emulator checks covered nested loading, 32-bit arithmetic,
DOSKEY aliases, RUNEXT associations, Atari 850 handler installation,
UltraSpeed SIO, and BW-DOS VERS. The archived SDX comparisons for
`crunch` and `rent` also failed on the earlier image.

With the same
emulator setup before and after the geometry change, a 40 KiB copy took
595 frames, 120 ordinary seeks took 228 frames, and 120 seeks across
1,200 extents took 834 frames on each image. A BW-DOS probe opened a
64-byte raw directory path with L2 active and read 1,024 bytes one CIO
call at a time. The single-shadow build took 602 frames, down from 631
with two shadows. In a dispatch probe of 120 unmatched extensions,
stock RUNEXT took 707 frames and the same association file in RAM took
706. Both association pointers survived warm reset.

## Original findings and acceptance checks

Before this pass, the standard build had a fixed kernel `MEMLO` of
`$1702`. The four-line history raised cold-prompt `MEMLO` to `$1803`. The
first two optimization passes already recovered 199 bytes of fixed main
RAM and 148 bytes in the tracked filesystem workspace. The estimates
below record the original proposals.

## Baseline

| Allocation | Range or size | Notes |
| --- | --- | --- |
| Fixed main RAM | `$0700–$1701`, 4,098 bytes | Includes the ABI tables and any padding in the kernel span |
| Initialized kernel span | `$0700–$1132`, 2,611 bytes | Ends at `KEND` |
| Main-RAM SIO buffer | `$1133–$1332`, 512 bytes | Can hold a complete sector while the OS ROM is visible |
| Remaining fixed main-RAM data | 975 bytes | Includes 237 bytes of loader state and workspace |
| Default prompt history | 257 bytes above fixed `MEMLO` | Four 64-byte slots and one terminator |
| Tracked workspace under OS ROM | `$C280–$C703`, 1,156 bytes | 300 drive bytes, 401 FCB bytes, 36 cache metadata bytes, 209 filesystem working bytes, and 210 other bytes |
| Tracked workspace headroom | 163 bytes under the size check | 252 physical bytes remain before the first cache buffer at `$C800` |

The fixed-main-RAM size check caps the standard build at `$17C9`. The
assembled cartridge variants have `MEMLO=$1702` on AtariMax, U1MB, and
SIC!, `$1704` on IDE Plus, and `$171B` on SIDE, SIDE2, SIDE3, and MyIDE II.
SIDE3 has just two bytes before the fixed pre-COMTAB boundary, so the
19-byte gap there in the standard build is unsuitable for common code.

The standard cartridge listings show 4,517 bytes free in the loader
bank, 3,167 in the device bank, 2,086 in lib2, 995 in FMS, 892 in the
library, and 69 in the command processor, all measured before the fixed
cartridge trailer. Recheck every variant when moving code.

Sources: [kernel layout](eos/kernel.asm), [resident-size gate](tools/check_resident_size.py),
[filesystem layout](eos/fmsdata.icl), [main-RAM data](eos/libdata.icl),
and the generated `build/*/kernel.lab` labels.

## Prioritized fixed main RAM changes

### M1 Move the MEMLO ownership helper into loader ROM

- [x] Remove the **24-byte** `k_ownml` routine from resident RAM.
  The loader already runs in its ROM bank for its calls. Library
  `MALLOC` can use a new loader-bank entry through `farcall`.
- Preserve A, X, Y, the relevant flags, the active bank, and ownership
  tracking for resident drivers that deliberately change `MEMLO`.
  Verify nested loads, resident installation, load-only and unload,
  and warm-reset restoration.

Sources: [resident helper](eos/kernel.asm#L487), [loader](eos/ld.asm),
[MALLOC update](eos/lib.asm#L1329).

### M2 Parse the CRUNCH argument in place

- [x] Remove the **27-byte** `ge_rawp` copy. Scan the parameter in
  `LBUF`, retain its start and bounded end, and normalize only the output
  into `COMFNAM`. The existing parser scratch can hold the bounds if its
  liveness check holds. Otherwise deduct the new scratch bytes from the
  estimate.
- Preserve the 26-byte scan cap, the six-character device-prefix scan,
  drive and CIO device handling, exact filename case, `FILLEN`, and
  `BUFOFF` behavior at blanks, commas, EOL, and a truncated argument.
  Test immediately adjacent parameters and empty arguments.

Sources: [CRUNCH and device parser](eos/lib.asm#L2290),
[buffer declaration](eos/libdata.icl#L10).

### M3 Move arithmetic scratch beneath the OS ROM

- [x] Move the **16-byte** `md_a/b/r/t` work area out of main RAM.
  Multiply and divide can each map RAM once around the arithmetic and
  restore the caller's PORTB on exit. Save PORTB locally so a caller's
  outstanding ROM mapping is preserved.
- The implementation consumes 17 bytes of hidden RAM, including a
  byte to save PORTB. Preserve carry, divide-by-zero
  behavior, the big-endian `COMTAB` interface, and the different operand
  side effects of multiply and divide. Check callers with OS ROM visible
  and already hidden. Keep this independent from the string parsers.

Sources: [arithmetic ABI and implementation](eos/lib.asm#L1484),
[scratch arrays](eos/libdata.icl#L84).

### M4 Parse CIO filenames directly and fix the raw-directory overrun

- [x] Remove the **68-byte** filename buffer by making the parser accept
  the original CIO string and unit. Avoid constructing a second
  `Dn:` string. Use one byte to bound the CIO rename operand. Preserve the
  drive-mapping behavior and the
  legacy input bound. Have mode-6 listing setup re-parse the caller
  string after `kd_check`, which overwrites `path`.
- Static inspection found a separate correctness issue in the same
  path. If copying reaches index 67 and BW-DOS raw-directory mode is
  active, `d_name` replaces the terminator with `/` and writes EOL at
  index 68. The array has indices 0–67. In the standard build that
  store reaches `l2_pb` at `$1701`. Bound the suffix independently if
  the parser refactor is deferred.
- Exercise CIO OPEN and XIO with direct and aliased drives, mode 6,
  ordinary and raw directory opens, EOL and NUL input, and names at
  the boundary. Test the longest raw open with L2 active and verify
  that its bank selector and subsequent disk access survive.

Sources: [CIO copy and suffix](eos/dev.asm#L798),
[mode-6 setup](eos/lib2.asm#L211), [adjacent arrays](eos/libdata.icl#L293).

M1–M4 project a combined upper estimate of **135 main-RAM bytes**, or
`MEMLO=$167B` on the standard image. M3 shifts 16 of those bytes into
hidden RAM. M4 may need a small amount of replacement state.

## Command editor and other allocations above MEMLO

### R1 Reuse the default history when DOSKEY is installed explicitly

- [x] Avoid **256 bytes of duplicate main RAM** on configurations that
  install explicit DOSKEY after cold boot. The boot bank calls
  `dk_default` before configuration processing. `dk_load` then runs
  through `dl_new`, which points `dk_h` at a new four-slot allocation
  and leaves the original slots below `MEMLO`.
- Keep that history allocation and reserve only the separate 128-byte
  `&` continuation area and aliases. Currently `dk_pp` derives the
  continuation address from `dk_h+256`. Decouple the two addresses, for
  example by deriving it from the alias area's base. Account for any
  new pointer bytes. Preserve the current history-reset behavior on
  explicit installation and check replacement after a failed alias load.
- The one-byte terminator in the default-only allocation is a small
  independent cleanup if alias parsing remains guarded by a nonzero
  alias length. A larger change that removes the whole allocation
  already includes that byte.

Sources: [cold-boot editor install](eos/boot.asm#L205),
[DOSKEY allocation and continuation](eos/dk.icl#L27).

### R2 Put history in an unused page of the existing L2 bank

- [x] Recover **257 main-RAM bytes** on builds that have an active
  second-level cache. Its metadata fits in `$4000–$40FF` and its first
  data slot begins at `$4200`. The intervening `$4100–$41FF` holds all
  four 64-byte history slots without taking a second bank or reducing
  the 31-slot cache.
- Finish M4 before relying on `l2_pb` for history. Preserve PORTB around
  copying on recall and save, and leave the bank mapped out before
  keyboard or screen calls. Define history lifetime on warm reset,
  `USE` changes, and reassignment of the L2 bank. Preserve the full
  history in ordinary RAM on machines without L2. Coordinate with R1
  so explicit DOSKEY uses the same backing store.

Sources: [L2 bank layout](eos/l2.icl#L11),
[cache-bank selection](eos/boot.asm#L351), [history slots](eos/dk.icl#L13).

### R3 Stream the stock RUNEXT associations from cartridge

- [x] Use a read-only path for the built-in `CAR:runext.cfg`.
  The file is 527 bytes in the current tree. `rx_load` reads it into
  main RAM and stores another terminator, so enabling the stock
  associations currently retains **528 bytes**. A ROM-backed reader
  would recover that amount minus any refill buffer and bookkeeping.
- Keep a RAM-backed path for custom association files. Verify modifiers,
  percent substitution, comments, listing, and warm reset. Measure
  command-dispatch cost with the ROM reader. The default boot setup
  does not enable RUNEXT, so this gain only applies when it is loaded.

Sources: [RUNEXT implementation](eos/rx.icl),
[stock association file](eos/carfiles/RUNEXT.CFG).

## Smaller changes and larger prototypes

M5–M7 and H1–H4 are implemented. M6 replaces eight fixed serial-state
bytes with a status byte and uses the stack for each SIO call's state.
M7 relocates the five block tables. H1 releases `$CF00–$CFBF`. H2
replaces a 44-byte header copy with six bytes. H3 removes two unused fields
from the internal FCB. H4 removes 30 tracked bytes and checks the sector
size in the volume header before using it.

| Item | Potential gain | Design and acceptance check |
| --- | ---: | --- |
| M5 Shorten the resident BASIC trampoline | 9 main-RAM bytes | Move initial stack setup and the two pushes of the run-vector return address into the BASIC command, its only caller. Leave cartridge disable, PORTB changes, and BASIC vector dispatch in RAM. Compare cold BASIC, DOS return, and warm reset, especially on IDE Plus where BASIC ROM takes priority. [Entry](eos/kernel.asm#L717) |
| M6 Stack-save the OS SIO caller's state | Up to 8 bytes of fixed data before code overhead | `kv_vs`, `kv_pm`, and `kv_sk` live around one `SIOV` call. Push them and restore the vectors before enabling serial IRQs. Budget the extra stack depth, status preservation, and any extra resident instructions. Keep the six cold-start `os_vs` bytes. Test concurrent serial I/O, PBI fallback, and warm reset. [SIO wrapper](eos/kernel.asm#L572) |
| M7 Use transient loader workspace | Up to 144 bytes of idle main RAM before bookkeeping | The 64-byte `ld_buf` and five 16-entry block tables are load-time state. A prototype can allocate scratch per load or map selected state beneath the OS ROM. Preserve peak space for absolute loads and protect state across INIT, child loads, and unwind. Do not treat memory taken from the active program heap as a net gain during a load. Verify ordinary and banked relocation before considering a larger refill. [Loader workspace](eos/libdata.icl#L226) |
| H1 Use one BW-DOS page-7 shadow | 192 hidden bytes | Only the inactive 192-byte image needs saving. Swap against one image, keep the visible page and DOSVEC paired, leave `$CFC0–$CFFF` available to FORMAT, and check legacy `SECBUF` users at `$CE00`. Benchmark byte-at-a-time CIO, where the added work per swap matters. [Swap routines](eos/bw.icl#L137) |
| H2 Read the directory header without overwriting the pending entry | Up to 44 hidden bytes outside the tracked workspace | `ent_write` copies `fs_ent` twice because `open_dir` reads the header into it. Gather the required header fields from the cached first sector on the internal seek path, or use a smaller header-only scratch buffer. Preserve full-record checks, sparse/corrupt header handling, and error returns. Test rename, write close, directory growth, and 128-byte media. [Entry write](eos/fmsw.icl#L731) |
| H3 Trim the unused internal FCB fields | 2 hidden bytes | Store `fc_hnd` and `fc_scan` for eight external slots. The ninth slot handles internal directory reads and never takes a public handle or performs a search. Verify eight simultaneous searches, mixed reads and writes, and reset cleanup. [FCB layout](eos/fmsdata.icl#L33) |
| H4 Encode the mounted sector size once per drive | Up to 30 hidden bytes | Three arrays currently hold size low, size high, and log2. A single code can distinguish unmounted, 128, 256, and 512 bytes. Decode in ROM and hoist the geometry lookup out of traversal loops where possible. Benchmark before accepting this change. [Drive geometry](eos/fmsdata.icl#L12) |

H1 could also back DOSKEY on a stock machine. Its 192-byte
freed region can hold three history slots. The fourth can fit in the
tracked workspace. That optional layout is independent of the implemented
L2 path. The freed region is currently available and the formatter's
saved line and control bytes have their own addresses.

## Boundaries and verification

- Keep full 512-byte sectors on the OS SIO path. The buffer is also used
  for banked transfers, header I/O, and APT probing. Reusing it for
  loader data would allow a refill to overwrite data still in use.
- Keep the fixed page-7 and COMTAB ABI, the OS font and interrupt
  vectors, and the program space offered by `USE OSRAM`. Do not
  count that space as a free gain if a new fixed reservation reduces
  the RAM applications can allocate.
- Keep the pipe and conditional continuation buffers independent.
  Both can be live when a command line combines pipes and conditionals.
  Check scratch lifetimes through banking, callbacks, and nested loads
  before overlaying other arrays.
- After changes, compare `KEND`, `K_MEMLO`, `FMS_END`, live cold and warm
  prompt `MEMLO`, and the affected ROM banks. Use `make resident-size`
  and rebuild `eos u1mb sic flash ideplus`. Run
  `make eostest-eosfs` with the targeted CIO, DOSKEY, loader, serial or
  BW-DOS tests appropriate to the change.
- Track performance with the same before and after emulator setup.
  The previous pass measured 34 frames for a 40 KiB copy and 228
  frames for 120 ordinary seeks on both builds. The 1,200-extent
  seek workload measured 830 frames before and 833 after.
