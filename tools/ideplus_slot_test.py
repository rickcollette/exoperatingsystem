#!/usr/bin/env python3
"""Upgrade an emulated IDE Plus from SDX or its installed EOS and check flash.

--flash-protected builds a test-only flasher whose sector 2 reports the
Am29F040B protected value; the exported chip must remain unchanged.

usage: ideplus_slot_test.py [--eos] [--write-protect] [--bad-padding]
       [--flash-protected] SDX.rom BIOS.rom
"""
import subprocess
import sys
import time
from pathlib import Path

import emu
import eos_test as eos
import ideplus_test as ide

OUT = emu.BUILD / 'ideplus-slot-test'
ROM = emu.BUILD / 'EOS_IDEPLUS.rom'
ATR = emu.BUILD / 'EOSIDE.atr'


def wait_screen(snapshot, line, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        memory = eos.wait_dump(snapshot, 2)
        if memory is not None and line in eos.screen(memory):
            return True
    return False


def main():
    emu.ensure_display()
    args = sys.argv[1:]
    native = '--eos' in args
    protected = '--write-protect' in args
    bad_padding = '--bad-padding' in args
    flash_protected = '--flash-protected' in args
    args = [arg for arg in args if arg not in
            ('--eos', '--write-protect', '--bad-padding', '--flash-protected')]
    if len(args) != 2:
        raise SystemExit(__doc__.split('usage:', 1)[1].strip())
    if native and (bad_padding or flash_protected) or bad_padding and flash_protected:
        raise SystemExit('refusal modes run separately from SDX only')
    sdx, bios = (Path(arg).resolve() for arg in args)
    OUT.mkdir(parents=True, exist_ok=True)
    disk = OUT / 'hd.img'
    ide.hd_image(disk)
    devices = ide.ide_device(disk)
    devices[0]['params']['enablesdx'] = True
    devices[0]['params']['writeprotect'] = protected

    question = OUT / 'confirm.bin'
    mem = OUT / 'eos-prompt.bin'
    saved = OUT / 'installed.rom'
    screenshot = OUT / 'install.png'
    for path in (question, mem, saved):
        path.unlink(missing_ok=True)
    with (emu.BUILD / 'ideplus' / 'kernel.lab').open() as labels:
        prompt = next(int(value, 16) for _, value, name in
                      (line.split() for line in labels if len(line.split()) == 3)
                      if name.upper() == 'K_PROMPT')
    watch = f'bp ${prompt:04X} ".writemem {emu.win(mem)} 0 L10000; g"'
    # The OS editor's GET BYTE vector contains the entry point minus one.
    confirm = (f'bx "pc = @(dw($E404) + 1)" '
               f'".writemem {emu.win(question)} 0 L10000; g"')
    initial_sdx = sdx
    if native:
        current = bytearray(ROM.read_bytes() + sdx.read_bytes()[ROM.stat().st_size:])
        current[30 * 0x2000 + 0x100] ^= 0x01  # unused bank: prove an update happened
        initial_sdx = OUT / 'upgrade-native-source.rom'
        initial_sdx.write_bytes(current)
    firmware = {'kmkjzide2': bios, 'kmkjzide2_sdx': initial_sdx}
    disk_image = emu.BUILD / 'EOSMAINT.atr' if native else ATR
    if bad_padding:
        invalid = bytearray(ROM.read_bytes())
        invalid[28 * 0x2000 + 0x100] = 0x5A
        bad_rom = OUT / 'bad-padding.rom'
        bad_rom.write_bytes(invalid)
        disk_image = OUT / 'bad-padding.atr'
        subprocess.run([sys.executable, str(emu.ROOT / 'tools' / 'mkideplus.py'),
                        str(disk_image), str(bad_rom),
                        str(emu.BUILD / 'etk' / 'IDEFLSH.COM')], check=True)
    if flash_protected:
        locked = OUT / 'IDELOCK.COM'
        subprocess.run(['mads', 'IDEFLSH.asm', '-s', '-D:IDEPLUS_TEST_LOCK=1',
                        '-i:' + str(emu.BUILD),
                        '-i:' + str(emu.ROOT / 'eos' / 'carcmd'),
                        '-o:' + str(locked)], cwd=emu.ROOT / 'toolkit', check=True)
        disk_image = OUT / 'flash-protected.atr'
        subprocess.run([sys.executable, str(emu.ROOT / 'tools' / 'mkideplus.py'),
                        str(disk_image), str(ROM), str(locked)], check=True)
    with emu.Session(OUT, [disk_image],
                     name='upgrade-native' if native else 'upgrade',
                     memsize='576K', turbo=True,
                     devices=devices, firmware=firmware, fastboot=False, real=True,
                     debugcmds=[watch, confirm], extra_args=['/autotest']):
        wid = emu.window_id()
        try:
            prompt_line = '[D1:/]' if native else 'D1:'
            if not wait_screen(mem if native else question, prompt_line, 30):
                raise RuntimeError(f'Initial prompt did not appear. See {screenshot}')
            question.unlink(missing_ok=True)
            mem.unlink(missing_ok=True)
            emu.type_line(wid, 'IDEFLSH EOSIDE.ROM')
            if bad_padding:
                if not wait_screen(question, 'Not an EOS IDE Plus SDX slot image', 90):
                    raise RuntimeError(f'Invalid padding was not refused. See {screenshot}')
            elif flash_protected:
                if not wait_screen(question, 'Write (Y/N)?', 90):
                    raise RuntimeError(f'Flash confirmation did not appear. See {screenshot}')
                emu.keys(wid, 'y', 'Return')
                time.sleep(3)
                emu.keys(wid, 'F8')
                subprocess.run(['xdotool', 'type', '--delay', '20',
                                f'.writemem {emu.win(mem)} 0 L10000'], check=True)
                emu.keys(wid, 'Return')
                result = eos.wait_dump(mem, 10)
                if result is None or not any('Unknown or protected flash: not written' in line
                                              for line in eos.screen(result)):
                    raise RuntimeError(f'Protected sector was not refused. See {screenshot}')
            else:
                if not wait_screen(question, 'Write (Y/N)?', 90):
                    raise RuntimeError(f'Flash confirmation did not appear. See {screenshot}')
                emu.screenshot(OUT / 'confirm.png')
                emu.keys(wid, 'y', 'Return')
                result = eos.wait_dump(mem, 150)
                if result is None:
                    raise RuntimeError(f'EOS prompt did not appear. See {screenshot}')
                lines = eos.screen(result)
                if not any('EOS v' in line for line in lines):
                    raise RuntimeError(f'Unexpected screen at the EOS prompt: {lines!r}')
                print('\n'.join(line for line in lines if line), flush=True)
                mem.unlink()
                emu.keys(wid, 'F5')
                if eos.wait_dump(mem, 20) is None:
                    raise RuntimeError('EOS warm reset did not return to its prompt')
            # Save the flash through Altirra and compare the bytes, including
            # everything above the five sectors the installer should change.
            if not flash_protected:
                emu.keys(wid, 'F8')
            time.sleep(1)
            subprocess.run(['xdotool', 'type', '--delay', '50',
                            '.autotest_cmd System.SaveFirmwareIDESDX'], check=True)
            emu.keys(wid, 'Return')
            if not ide.save_dialog(saved):
                raise RuntimeError('Altirra did not open the SDX firmware save dialog')
            deadline = time.monotonic() + 10
            while time.monotonic() < deadline:
                if saved.exists() and saved.stat().st_size == 0x80000:
                    break
                time.sleep(0.25)
            image = ROM.read_bytes()
            expected = (initial_sdx.read_bytes().ljust(0x80000, b'\xff')
                        if bad_padding or flash_protected
                        else image + initial_sdx.read_bytes().ljust(0x80000, b'\xff')[len(image):])
            if saved.read_bytes() != expected:
                raise RuntimeError('SDX flash differs from the image and preserved upper sectors')
        finally:
            emu.screenshot(screenshot)
    if bad_padding:
        print('IDE Plus invalid padding refused before erase; flash unchanged')
    elif flash_protected:
        print('IDE Plus protected flash sector refused before erase; flash unchanged')
    else:
        print('IDE Plus %s upgrade%s, warm reset and flash comparison passed' %
              ('EOS' if native else 'SDX', ' with storage write protection on' if protected else ''))


if __name__ == '__main__':
    main()
