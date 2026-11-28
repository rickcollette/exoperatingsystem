# EOS performance review

Performance reviews on the build with fixed `MEMLO=$161E` and under-ROM
workspace ending at `$C745`. Implementation status is recorded with each change. Each measured
change was assembled into a separate test cartridge from the same sources
and tested in Altirra.

## Implementation progress

The runtime CP buffer from pass 5 is implemented. The moving extent pointer,
local command folding, and guards for unusable L2 calls from the first review
are now implemented in the working tree. The L2 copy-direction change was
reverted after the 320K benchmark exposed incorrect directory lookup. The whole-byte
bitmap shortcuts for FORMAT and dirty mount from pass 12 are also implemented.
Exact EOSFS opens now probe nine directory entries around the previous match
in the same mounted directory when it is at least 768 bytes, with a full scan
after a miss. This cuts the three late opens in the standard accurate-drive
fixture from 2,772 to 1,823
frames on 64K and from 2,722 to 1,660 frames on 320K. The corresponding
directory reads fell from 150 to 56 on 64K; SDX read 82.
The remaining entries below are review findings and proposed changes. Their
prototype timings are measurements of isolated cartridges, not results for
the current combined working tree.

The native EOSFS suite passed all 60 cases with the directory hint. The first
run had halted in `ramdisk-320K` with the L2 copy-direction change; that case
passed after its revert and after the final lookup adjustment.
The standard file and PRINTF benchmarks were rerun after the revert and
after increasing CP's transient buffer. On 64K, the 40 KiB fast-disk copy
took 563 frames and the accurate-drive copy took 4,756 frames. Accurate-drive
copy had taken 6,679 frames with the 4 KiB buffer. The 320K copy took 4,696
frames with accurate drive timing. Other workloads and the SDX comparison
are in [Benchmark results](docs/BENCHMARKS.md).

## First review measurements

| Change | Workload | Current | Prototype | Time saved |
| --- | --- | ---: | ---: | ---: |
| Advance the extent pointer by four bytes | 120 seeks across 1,200 extents, 64K | 833 | 790 | 5.2% |
| Choose L2 copy direction once | Same fragmented seeks, 320K | 750 | 680 | 9.3% |
| Combine the extent and L2 changes | Same fragmented seeks, 320K | 750 | 630 | 16.0% |
| Map the RAM disk bank once for the SIO buffer | 40 KiB copy within O:, 320K | 542 | 434 | 19.9% |
| Same RAM disk change | 40 KiB copy from O: to D1:, 320K | 583 | 480 | 17.7% |
| Fold command names in the command processor | 120 runs of a small disk command, 64K | 813 | 784 | 3.6% |
| Increase CP's transfer buffer from 256 bytes to 1 KiB | 40 KiB copy within D1:, 64K | 599 | 577 | 3.7% |
| Same CP change with accurate drive timing | Same copy, emulated US Doubler, 64K | 7,890 | 4,893–4,894 | 38.0% |
| Skip L2 calls that cannot do work | Same D1: copy, 64K | 599 | 593 | 1.0% |

Times are emulated NTSC frames. All tests used Altirra's fast disk
settings except the accurate-drive CP test, which used `SIOSET 1 US`
and was repeated in reverse order. The independent L2 copy change also
improved ordinary 320K seeks from 301 to 287 frames. The extent-pointer
change left the four ordinary 64K workloads unchanged. The RAM disk
change improved D1: to O: from 574 to 567 frames. Copies were checked
byte for byte. The fragmented fixture passed a filesystem check after
erasing the file.

Start with the paired extent and L2 changes, the RAM disk buffer fast
path, a runtime CP buffer, and local command-name folding. They require
no new permanent buffers. Follow with a directory scan that can skip
nonmatching entries in a cached sector, exact lookup in CAR:, and a
single open for shell commands. Those three reach more workloads and
need broader validation.

## Pass 1 — EOSFS and SIO

1. **Walk extent lists with a moving pointer.** `locate_x` recomputes
   `zp_t = zp_p + 4 + 4 * xs_j` for each candidate. Initialize `zp_t` once
   per list sector and advance it by four for each skipped extent. Keep
   `xs_j` available to the sparse-write path. The prototype removes the
   repeated call and offset calculation without adding FCB state. Also
   consider hoisting the extent-slot limit out of the loop. Test gap
   splits, the last slot, 128/256/512-byte sectors, and both seek
   directions. [eos/fmsx.icl](eos/fmsx.icl#L84)
2. **Reject nonmatching directory records in the cache.** Exact opens
   and component lookup currently invoke `rd_core` and copy all 44
   bytes before testing a record. Iterate through complete records in the
   cached sector, comparing status, name length, and exact name. Copy
   out the match and use the existing read path for records that span
   sectors. Keep the general wildcard and public search behavior until
   the fast path is validated. A 300-entry test took 405 frames for three
   late opens and their short TYPE output, so measure open-only and list
   workloads as well. [eos/fms.asm](eos/fms.asm#L1254)
3. **Free a range of bitmap bits at once.** `fx_run` calls back into the
   FMS for each data sector, and `bitpos` shifts and looks up the bitmap
   for every bit. Break each extent at bitmap-sector boundaries and
   update edge masks plus whole bytes inside each range. Update free
   counts and dirty state for the range actually applied. Retain mount
   and flush ordering, and test a trim or erase that crosses a bitmap
   sector or encounters an I/O error. This targets erase and truncate,
   which the seek-only change leaves largely unchanged.
   [eos/eosx.icl](eos/eosx.icl#L91) [eos/fmsw.icl](eos/fmsw.icl#L1154)
4. **Read aligned whole data sectors directly into safe caller buffers.**
   Writes already have a direct path for newly allocated whole sectors.
   Reads go through the cache and can also copy through the OS SIO
   buffer. Try a read fast path on a full-sector cache miss into main RAM
   below the cartridge. Check both caches first, preserve dirty writes
   and stream eviction, and handle partial/EOF reads, short boot
   sectors, sparse holes, mapped callers, and the PBI path.
   [eos/fms.asm](eos/fms.asm#L1021) [eos/eosx.asm](eos/eosx.asm#L217)
5. **Batch more data per CP update.** A larger buffer does help, but
   embedding the extra 768 bytes in the executable grew CARFS from 15
   banks to 16. IDE Plus already uses all 24 available banks. Allocate a
   larger buffer during CP execution when memory permits and keep a
   256-byte fallback. Compare same-drive and cross-drive copies with
   both fast disk settings and accurate drive timing. Validate short
   reads and writes, low memory, and source/destination equality.
   [toolkit/CP.asm](toolkit/CP.asm) [tools/mku1mb.py](tools/mku1mb.py#L15)

## Pass 2 — loader and CAR:

1. **Find exact CAR: names through a ROM index.** Each open starts at
   directory entry zero and copies 24 bytes from another bank for each
   test. Generate a sorted index from the same input manifest and binary
   search it for exact names. Preserve blob order for wildcard opens and
   directory listings. Compare repeated first-entry, last-entry, missing,
   and mixed-case names. This pairs well with removing the shell's second
   open. [eos/car.asm](eos/car.asm#L251) [tools/mkcarfs.py](tools/mkcarfs.py)
2. **Hand the loader the file the shell already opened.** `runnm`
   finds and opens the command, closes it, then calls the loader, which
   parses the same name and opens it again. Add a private loader entry
   for an open handle. Hand over the resolved name and device, and claim
   the handle at the correct loader level so errors, INIT routines,
   nested loads and unload still close it. Preserve the public `U_LOAD`
   entry and error text. Benchmark both early and late search-path hits.
   [eos/cp.asm](eos/cp.asm#L296) [eos/ld.asm](eos/ld.asm#L96)
3. **Keep a fixup target's memory index and map position handy.**
   `fix` calls `bank_in` and `bank_out`; both map the hidden tables and
   look up the same index for each relocation. Resolve the index when a
   fixup stream selects a target, including the `$FE` target change.
   Keep the caller's mapping across file refills and preserve the
   `$FD` absolute fixup path. Benchmark relocation-heavy programs and
   verify main-memory, banked, external-symbol and truncated loads.
   [eos/ld.asm](eos/ld.asm#L744)
4. **Index the static ROM symbol table.** `lookup` walks the resident
   override list and then linearly scans the ten-byte ROM records.
   Leave resident precedence and public symbol enumeration intact.
   Generate a first-byte range table for the ROM fallback, or a sorted
   lookup index if existing enumeration depends on record order.
   Measure common and absent imports on large relocatable programs.
   [eos/ld.asm](eos/ld.asm#L970) [tools/mksymtab.py](tools/mksymtab.py)
5. **Scale CAR: seeks by bank boundaries.** `ca_pos` starts at the file
   base and advances in 255-byte increments. Add the 24-bit position to
   the original offset and reduce it by the `$1FF0` payload per bank.
   Validate exact trailer boundaries, EOF, and seeks across several
   banks. This is most useful for readers that reposition within large
   cartridge files. The loader already streams most block data directly
   after consuming the bytes buffered with a header.
   [eos/car.asm](eos/car.asm#L455) [eos/ld.asm](eos/ld.asm#L916)

## Pass 3 — shell and command output

1. **Fold bare command names locally.** `try` calls the library bank
   for every character even when it is already lowercase. Match
   `TOLOWER` in the command-processor bank by clearing the inverse
   bit before the A–Z checks. Keep explicit paths and device names
   exact-case. The measured batch ran a 15-character bare command 120
   times. Check punctuation, mixed case, missing commands, and the
   command-processor bank limit on all carts.
   [eos/cp.asm](eos/cp.asm#L2084)
2. **Use a short path for lines without shell syntax.** Substitution
   copies a plain line twice, then conditionals, pipes, redirection,
   and argv each scan it. Use a conservative first scan for substitution
   and operator characters. Skip passes whose syntax is absent, and
   retain argv generation and the pipe/redirection cleanup for an
   inherited stage. Route lines with quoting, escapes, variables,
   redirection or operators through the current logic. Benchmark batch
   commands and interactive commands separately.
   [eos/cp.asm](eos/cp.asm#L173) [eos/lib2.asm](eos/lib2.asm#L728)
3. **Reduce work per byte in CAT and redirected TYPE.** Both read and
   write one byte per iteration through the library, even when the input
   and output are ordinary files. Stream eligible transfers through the
   existing block APIs using a small transient buffer. Keep TYPE's
   screen wrapping and paging, CAT's line numbering, and byte-oriented
   devices on their existing behavior. Test file, NUL:, console, and
   pipe destinations with binary and text input.
   [toolkit/CAT.asm](toolkit/CAT.asm) [eos/cp.asm](eos/cp.asm#L2388)
4. **Shorten the common root-directory prompt path.** A prompt with
   `$P` calls `kd_cwd` and walks directory headers. Check for the trusted
   mounted root after the ordinary mount step and return the root path
   without rebuilding it. Reuse a cached non-root path only if it can be
   keyed to the mounted volume and invalidated by directory changes,
   renames, remaps, and reset. Keep current error and disk-swap behavior.
   [eos/cp.asm](eos/cp.asm#L3034) [eos/fms.asm](eos/fms.asm#L401)

## Pass 4 — banking, cache and compatibility

1. **Choose the L2 copy direction before the byte loop.** Swap the
   pointers once when reading from L2, then use one copy loop. The
   prototype removes 7–9 cycles per byte from the inner loop without
   changing the cache policy or the L2 history page. Check both directions
   on each sector size, multiple drives, and cache invalidation.
   [eos/l2.icl](eos/l2.icl#L185)
2. **Map the RAM disk bank once for a safe buffer.** The current RAM
   disk driver switches PORTB for each byte to support callers whose
   buffers overlap the bank window. The prototype restricts the new
   loop to the known main-RAM SIO buffer, with 128- and 256-byte
   transfers and `memreix=0`. Keep the current loop for banked and
   boundary-crossing buffers. Check PORTB, interrupt state, and reads
   and writes at a bank boundary before expanding the safe range.
   [eos/dev.asm](eos/dev.asm#L1131)
3. **Skip L2 get/put calls that cannot work.** On an L1 miss with L2
   disabled, go straight to the disk. Give an evicted slot to L2 only
   when L2 is active, the slot is valid, and the stream has not consumed
   it. The prototype helps 64K a little, with no consistent 320K gain.
   Keep the separate invalidation calls that also settle the byte
   window. [eos/fms.asm](eos/fms.asm#L646) [eos/l2.icl](eos/l2.icl#L137)
4. **Measure which sectors benefit from L2.** The ordinary seek workload
   took 241 frames on 64K and 301 on 320K. Even the faster L2 copy loop
   leaves 320K at 287 frames in the fast-disk setup. Count hits, misses,
   insertions and later reuse for metadata and file data separately.
   If one-time partial data reads dominate, test an admission rule
   that preserves space for reusable sectors. Compare fast and
   accurate drive timings before changing the policy.
   [eos/fms.asm](eos/fms.asm#L691) [eos/l2.icl](eos/l2.icl#L87)
5. **Let eligible BW-DOS GET/PUT calls use the resident byte window.**
   The compatibility handler swaps 192 bytes out and back even when
   the next byte is already in the active window. Check the resident
   fast-path preconditions before switching pages and fall back for
   refills, listings and CIO block transfers. Preserve the stack-depth
   check that distinguishes OS CIO from callers of handler vectors,
   and test page-7 buffers, DOSVEC and raw directory opens. This is a
   candidate with high potential and higher compatibility risk.
   [eos/bw.icl](eos/bw.icl#L93) [eos/kernel.asm](eos/kernel.asm#L1106)
6. **Use narrower internal calls where profiling shows repeated bank
   crossings.** `farcall` decodes inline operands and saves registers
   and flags around two bank selections. Start with local guards that
   remove calls outright. Consider a specialized stub or same-bank
   path only where the call-site contract and hardware latch state are
   known. Check interrupts, external cartridge users, and every latch
   implementation. Avoid expanding resident RAM for an unmeasured
   global rewrite. [eos/kernel.asm](eos/kernel.asm#L56)

## Second review measurements

These four passes used the repaired benchmark commands and isolated test
cartridges. The accurate-drive copy fixture uses 2,880 sectors of 256
bytes, with a 40 KiB copy on D1: and `SIOSET 1 US` on an emulated
US Doubler. The dense layout fills the intervening sectors with the
directory and seek fixtures from the benchmark. All copy outputs matched
the source byte for byte.

| Change | Workload | Current frames | Prototype frames | Time saved |
| --- | --- | ---: | ---: | ---: |
| Allocate up to 4 KiB at CP runtime | 40 KiB copy on densely filled D1:, accurate drive timing | 50,123 | 6,691 | 86.7% |
| Cache every new whole-sector write | Same dense copy and drive timing | 50,123 | 50,135 | Within 0.1% |
| Reuse the last extent at append | 40 KiB D1: copy, fast disk settings | 596 | 590 | 1.0% |
| Use a full-sector ATA transfer loop | SIDE, 128 raw reads of 1,024 bytes from a mapped CompactFlash partition | 332 | 146 | 56.0% |
| Read the length for named `wc -c` | 40 KiB regular D1: file, fast disk settings | 621 | 26 | 95.8% |

The runtime CP buffer, full-sector ATA loop, and named `wc -c` path
are the strongest candidates from this pass. The append shortcut is a
smaller independent change. The ATA timing is an emulator measurement
of reads. The existing raw multi-sector readback fixture also passed
with the prototype, including writes.

## Pass 5 — accurate-drive copy and allocation

1. **Allocate CP's larger buffer at runtime.** Implemented and tested.
   With the previous 256-byte
   buffer, the dense image put the source at sectors 8–167 and its
   copy at 2,168–2,327. Altirra's disk-command log showed 160 source
   reads and 160 destination writes, alternating 319 times. The 4 KiB
   prototype issued the same data commands and switched direction
   19 times. On a sparse image, where the destination started at
   sector 177, the stock copy took 8,764 frames. Test both layouts
   when tuning the allocation. CP now requests 32 KiB and tries
   16, 4, and 1 KiB on allocation failure, retaining the embedded 256-byte
   buffer as the final fallback. CARFS stayed at 15 banks, and
   prompt `MEMLO` returned to `$171E` after the prototype copy. The native
   suite now covers all low-memory fallbacks and verifies 40 KiB binary copies
   on 128-, 256-, and 512-byte media.
   [toolkit/CP.asm](toolkit/CP.asm#L62) [Benchmark results](docs/BENCHMARKS.md)
2. **Keep the direct-write path for ordinary streaming.** Forcing
   new whole sectors through the existing cache produced the same
   319 source/destination switches on the dense image. It also cost one
   extra traced command across boot, copy, and return to the prompt.
   A write-back experiment would need a policy that retains several
   destination sectors across reads, with an explicit flush boundary
   and the existing dirty-header ordering. Buffering in CP gets that
   batching benefit at the caller.
   [eos/fmsw.icl](eos/fmsw.icl#L903) [eos/fms.asm](eos/fms.asm#L727)
3. **Profile allocation scans separately on fragmented or nearly full
   disks.** `alloc` does a bitmap address calculation, cache lookup
   and bounds check for every candidate examined. After loading a
   bitmap sector, it can advance across occupied bytes in that sector
   using one buffer pointer. Recompute the bounds at a sector boundary
   and at wrap. Preserve the hint, the first free sector chosen, and
   the existing failure and dirty-state behavior.
   [eos/fmsw.icl](eos/fmsw.icl#L1046)

## Pass 6 — extent reuse and file handles

1. **Reuse the previous record when appending to a known extent.**
   After the current map scan reaches its terminator, `x_last` reads
   the same map again and walks it from slot zero. With no new sparse
   gap, the preceding record is already identifiable. The prototype
   used that record and retained the existing path for an empty or
   full map and for appends after inserting a gap. It also passed the
   normal write, rename, and erase fixture on 128-, 256-, and
   512-byte sectors.
   [eos/fmsx.icl](eos/fmsx.icl#L175) [eos/fmsx.icl](eos/fmsx.icl#L274)
2. **Remember the current logical extent for read-only handles.**
   An FCB remembers its current extent-list sector and its logical
   base, but every transfer scans the records again. Cache the
   logical interval and starting physical sector of the resolved
   extent, including a distinction for holes. Start with a single
   recent read cursor to bound workspace use. Guard against map
   changes through other handles, truncation, remounts and handle
   reuse. This differs from the four-byte cursor in pass 1, which
   improves one scan while it is running.
   [eos/fmsx.icl](eos/fmsx.icl#L56) [eos/fmsdata.icl](eos/fmsdata.icl#L37)
3. **Use the previous map link for nearby backward seeks.** A position
   below the remembered map base currently restarts the scan at the
   first map sector. A cached preceding map base can use the existing
   back-link for a bounded backward step. Test repeated reads around
   map boundaries and compare random seeks before using more state
   per handle. Preserve fallback on an invalid link.
   [eos/fmsx.icl](eos/fmsx.icl#L64)
4. **Avoid searching all FCBs for a known kernel handle.** Reads,
   writes, positioning, and byte-window settlement scan the external
   FCBs for their handle. A small reverse table under the OS ROM could
   make both lookups constant-time. Update it at allocate, close and
   reset, and check that a retired or reassigned handle still reports
   the right status. Measure before spending permanent workspace.
   [eos/fms.asm](eos/fms.asm#L898) [eos/fw.icl](eos/fw.icl#L65)
5. **Extend or rearm the byte window on 512-byte sectors.** The
   current one-byte length and low-byte position delta limit each
   active window. A refill within the same cache sector can bypass
   map lookup when the slot, direction, EOF bound and sector-end
   bookkeeping still match. Compare a rearm at the page boundary
   with widening the counter, which adds work to the byte hot path.
   Test NOTE and POINT, writes at EOF, directory listings and close.
   [eos/fw.icl](eos/fw.icl#L81) [eos/fw.icl](eos/fw.icl#L112)

## Pass 7 — CompactFlash and SD transfer loops

1. **Choose full-sector or partial-sector handling before the data
   loop.** The ATA path currently tests and decrements the caller's
   remaining length for every byte of a 512-byte block. The SIDE
   prototype subtracts a whole sector once, then uses two page loops.
   Retain the existing partial-block handling, which discards extra
   read bytes or pads a short write with zeros. Apply the same split
   separately to SIDE3's SPI path, where the read and write loops
   also do per-byte length work. Compare 128-byte probes, 512-byte
   sectors, raw multi-sector I/O, device errors, and mapped buffers
   on the affected variants.
   [eos/ide.icl](eos/ide.icl#L462) [eos/sd.icl](eos/sd.icl#L181)
2. **Use native ATA multi-sector reads on eligible file extents.**
   The ATA backend already programs a sector count for suitable
   raw requests. EOSFS currently sends one sector at a time. Pass a
   contiguous run from an extent through the existing backend only
   after identifying it as native ATA and checking the actual mapped
   unit, buffer window, extent boundary, and dirty cache entries.
   Start with reads. Write batching needs a way to account for a
   partially completed request, and serial SIO keeps its sector
   protocol. [eos/ide.icl](eos/ide.icl#L389)
   [eos/eosx.asm](eos/eosx.asm#L262)
3. **Keep the result of the IDE unit lookup across the save macro.**
   `id_d` finds the requested partition, then performs the same scan
   after `ID_SAVE` clobbers X. Carry the slot in Y across the macro
   and use it when initializing the driver's scratch. This removes a
   repeated search on mapped volumes without changing DCB semantics.
   [eos/ide.icl](eos/ide.icl#L224)

## Pass 8 — Toolkit commands that can avoid unnecessary reads

1. **Use file length for named `wc -c`.** The current command counts
   every byte even when bytes are the only requested field. The
   prototype queries length only for named DSK: or CAR: files and
   falls back to a scan when the device cannot report a length. The
   count stayed at 40,960 bytes. Reading the same data from redirected
   standard input and counting its 160 lines still used the stream
   path. Verify empty files, sparse lengths above 64 KiB, and combined
   flags. [toolkit/WC.asm](toolkit/WC.asm#L32)
2. **Seek backward in blocks for TAIL on named disk files.** TAIL
   reads from the start and compacts the retained data when memory
   fills. For a seekable file, read blocks backward from EOF, count
   ATASCII line endings to find the suffix, then stream that suffix.
   Keep the existing path for standard input and unseekable devices.
   Test an empty file, a final line without EOL, and a line larger than
   the available memory.
   [toolkit/TAIL.asm](toolkit/TAIL.asm#L30)
3. **Batch TAR payloads across archive records.** TAR uses a 512-byte
   buffer for each payload record. Read or write several whole records
   together when a transient buffer fits, while keeping distinct
   handling for headers, padding and partial final records. The useful
   comparisons are many small files versus large payloads with source
   and archive on the same drive. Check byte-identical archives and
   extraction against the existing native TAR fixtures.
   [eos/carcmd/TAR.asm](eos/carcmd/TAR.asm#L125)
   [eos/carcmd/TAR.asm](eos/carcmd/TAR.asm#L733)

## Third review measurements

These four passes use the repaired benchmarks and separate Altirra
test cartridges. The strongest results were on CAR: lookup and volume
maintenance. The smaller transfer-loop improvement applies to
ordinary EOSFS reads and writes.

| Change | Workload | Current frames | Prototype frames | Time saved |
| --- | --- | ---: | ---: | ---: |
| Binary-search exact names within the CAR: driver bank | 25 opens of `CAR:aliases.ini`, with TYPE output to NUL: | 414 | 273 | 34.1% |
| Fill uniform free bitmap bytes by range | Soft-format 8,192 × 256-byte sectors | 111 | 76 | 31.5% |
| Same FORMAT change | Soft-format 65,534 × 512-byte sectors | 444 | 154 | 65.3% |
| Add eight for a full free bitmap byte on dirty mount | Open/list a dirty 65,534-sector volume | 167 | 113 | 32.3% |
| Copy four bytes per loop in EOSFS read and write | 40 KiB D1: copy, fast disk, 64K | 596 | 589 | 1.2% |
| Same copy-loop change | Open and TYPE the last three files in a 300-entry disk directory, 64K | 409 | 401 | 2.0% |

The 720-sector soft format went from 57 to 54 frames. The format
fixtures passed host checks for the volume label, geometry, empty
directory, and free-sector count. The dirty-mount fixture recovered the
correct free count, restored the clean header, and preserved the
existing file. The CAR: prototype preserved wildcard results and the
errors for a missing name and an incorrect-case name. The copy-loop
prototype passed write fixtures at all three supported sector sizes.
The L1 cache prototype that skips aging
on a most-recently-used hit moved each standard benchmark by at most
one frame on 64K and 320K.

## Pass 9 — EOSFS memory transfers

1. **Copy four bytes per loop for pages and long tails.** Both
   `copy_n0` and `xcw0` branch for every byte or decrement an extra
   counter in the tail. The prototype groups four byte moves and
   retains a scalar remainder. It uses bank ROM for the extra
   instructions. Recheck unaligned pointers, records that straddle a
   sector, 0–3 byte tails, 256/512-byte boundaries, and mapped
   application buffers before replacing the loops. The 320K copy
   improved from 605 to 604 frames, so prioritize lookup and media
   changes first. [eos/fms.asm](eos/fms.asm#L1158)
   [eos/eosx.asm](eos/eosx.asm#L136)
2. **Calculate the EOF limit once per block read.** `rd_core`
   subtracts the current position from the file length before each
   sector, then caps the chunk against both that result and the
   request count. Establish the allowed byte count on entry and
   reduce it with the transfer. Preserve whether the original
   request exceeded EOF, the count returned after a partial error,
   and sparse zero-fill behavior. Measure larger FREAD requests
   after the runtime CP buffer is available.
   [eos/fms.asm](eos/fms.asm#L1021)
3. **Stage short runs when copying from the OS ROM.** `xcw_rom`
   changes PORTB and preserves interrupt state for each source
   byte before writing the under-ROM destination. A small main-RAM
   staging run could read under one mapping and write under the
   other. Keep a bounded interval with interrupts masked and use
   scratch with proven lifetime. This matters for callers writing
   ROM data, so measure that path before spending fixed RAM.
   [eos/eosx.asm](eos/eosx.asm#L181)

## Pass 10 — cartridge lookup and transfer

1. **Generate the exact-name index in CAR: driver ROM.** This
   tests the index proposed in pass 2. The prototype stores sorted
   name bytes plus pointers and original slot numbers in the
   driver bank. It reads the complete packed record only after
   it has the slot. Its table uses 1,554 ROM bytes for the current
   127 files, plus the search routine, with no additional CARFS
   bank. Generate the table from the same inputs that pack CARFS
   and size the slot number for the maximum supported entry count.
   Preserve the existing scan for glob matches and the existing
   listing order. [eos/car.asm](eos/car.asm#L251)
   [tools/mkcarfs.py](tools/mkcarfs.py)
2. **Keep a data bank selected across several complete pages.**
   `ca_read` limits every transfer to 255 bytes even when both
   the request and the current CAR: bank have more data.
   `k_bcopy` then switches out and back for each chunk. A separate
   full-page path could copy several pages per latch selection.
   Stop at the file end, caller buffer limit, or the fixed
   cartridge trailer. Preserve the existing short copy and
   support reads into mapped RAM. Benchmark large CAR: data reads
   and normal executable loading separately.
   [eos/car.asm](eos/car.asm#L302) [eos/kernel.asm](eos/kernel.asm#L1059)
3. **Use narrower numeric conversion for short directory lines.**
   The directory formatter divides a 32-bit value by ten for every
   digit in its sector counts. The date fields use a separate
   byte formatter. Try a narrower decimal path for the short
   sector columns, and keep the existing long conversion for
   byte sizes. Verify padding, sector sizes, and both the
   legacy and native directory formats. Measure separately from
   the cost of finding and copying directory records.
   [eos/lib2.asm](eos/lib2.asm#L611) [eos/lib2.asm](eos/lib2.asm#L646)

## Pass 11 — cache hits, mount and flush bookkeeping

1. **Leave the L1 aging shortcut below the measured priorities.**
   Checking for age zero saves the full aging sweep when the same
   slot is hit again, but the standard tests showed no consistent
   gain. A larger cache-policy experiment should count evictions
   and misses first. The aging mechanism also uses `$FF` for stream
   eviction, so include heavily repeated metadata hits and age
   saturation when comparing behavior.
   [eos/fms.asm](eos/fms.asm#L680) [eos/fms.asm](eos/fms.asm#L714)
2. **Measure repeated header reads when applications alternate drives.**
   The freshness check only remembers the last drive used. A short
   command-scoped cache of successful volume probes might help commands
   that open several files across drives in one operation. Avoid
   extending the lifetime until physical disk swaps, remaps and raw
   writes have been tested. Count header-sector reads for alternating
   opens on two emulated drives before making this resident state.
   [eos/fms.asm](eos/fms.asm#L567) [eos/fw.icl](eos/fw.icl#L34)
3. **Remember the dirty header's slot during a flush.** The second
   scan in `flush_drv` can find only the header after successful
   writes clear the other dirty flags. A saved and revalidated
   header slot could avoid the sweep. Keep the header write last,
   preserve the first I/O error and retry state, and verify that
   driver callbacks leave the remembered slot valid.
   [eos/fmsw.icl](eos/fmsw.icl#L1276)

## Pass 12 — volume creation and recovery

1. **Fill a complete free bitmap byte in one step.** FORMAT calls
   `mapbyte` for each byte of the bitmap and compares each of
   its eight sectors against the same free range. Since the
   formatter starts at zero and advances by eight, it can test
   the two ends and emit `$FF` for a byte entirely within the
   range. Retain the bit-by-bit path at boundaries. The prototype
   stays in the same CARFS bank count. Check reserved first
   sectors, the final partial byte, and optimized and
   nonoptimized layouts. [eos/carcmd/FORMAT.asm](eos/carcmd/FORMAT.asm#L779)
2. **Count a full free bitmap byte as eight during dirty mount.**
   The quick repair already skips zero bytes. Add the equivalent
   shortcut for `$FF` and retain the bit loop for mixed bytes.
   The prototype is most useful on mostly empty volumes. Check
   nearly full and fragmented volumes too, and verify that the
   repaired header is written with the existing flush ordering.
   [eos/eosx.asm](eos/eosx.asm#L341)
3. **Group raw RAM-disk dump and restore transfers within a RAM bank.**
   RDDUMP and RDLOAD work through ordinary disk-sized buffers.
   Where a RAM-disk request stays within one mapped 16 KiB bank,
   a block helper could amortize address decoding and map changes
   across several sectors. Split at bank boundaries and keep
   the current sector path for overlapping banked buffers. Verify
   the exact image format, restore length, and transfer failures.
   [toolkit/RDDUMP.asm](toolkit/RDDUMP.asm#L129)
   [toolkit/RDLOAD.asm](toolkit/RDLOAD.asm#L148) [eos/dev.asm](eos/dev.asm#L1131)

## Repeating the measurements

- The standard disk is a fresh 2,880-sector EOSFS ATR with 256-byte
  sectors. Time from one `TCK.COM` reading to the next. For sequential
  jobs use the stock `CP` command, `DIR D/ >>NUL:` with 60 entries,
  `SKT.COM` on a contiguous 300 KiB file, and three `TYPE` calls for
  the last files in a 300-entry directory.
- For the fragmented case, put the 1,200 data sectors in one-sector
  extents, with 63 records per map sector. Run the same `SKT.COM`,
  time the erase separately, and check the resulting volume. Use the
  same image geometry, data, emulator options and startup files for
  each comparison.
- The benchmark drivers use native EOSFS paths and `CP` on EOS, and
  SDFS paths and `COPY` on SDX. They check the frame readings, seek and
  open output, and copied bytes before accepting a timing.
  [tools/bench.py](tools/bench.py) [tools/speed.py](tools/speed.py)
- For implementation, keep the existing resident-size limits and
  rebuild the AtariMax, U1MB, SIC!, flash and IDE Plus variants. Run
  the normal EOSFS regression suite and add targeted tests for any new
  path that touches bank restoration, dirty sectors, or public ABI
  behavior.
