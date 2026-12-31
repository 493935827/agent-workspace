"""One-shot diagnostic: does the CH34x driver actually report CE_FRAME?

Reads ClearCommError's raw fFlags at several baud rates while the device
streams. Usage: python probe_ce_flags.py COM19 115200 9600 57600 ...
Each rate: open, drain, then sample (bytes received, fFlags) twice per second
for ~2.5s. Print a per-rate table. Read-only, never transmits.
"""
import ctypes
import sys
import time

import serial

GENERIC_RE = 0x80000000
STATUSES = [('CE_RXOVER', 0x0001), ('CE_OVERRUN', 0x0002), ('CE_RXPARITY', 0x0004),
            ('CE_FRAME', 0x0008), ('CE_BREAK', 0x0010), ('CE_TXFULL', 0x0100),
            ('CE_RXPAR?geloescht', 0x0080)]


class COMSTAT(ctypes.Structure):
    _fields_ = [('fFlags', ctypes.c_ulong), ('cbInQue', ctypes.c_ulong),
                ('cbOutQue', ctypes.c_ulong)]


def flags_for(handle):
    comstat = COMSTAT()
    errors = ctypes.c_ulong()
    ok = ctypes.windll.kernel32.ClearCommError(ctypes.c_void_p(handle),
                                               ctypes.byref(errors), ctypes.byref(comstat))
    return bool(ok), errors.value, comstat.fFlags, comstat.cbInQue


def fmt_flags(f):
    parts = [name for name, bit in STATUSES if f & bit]
    return '+'.join(parts) if parts else '-'


def probe_rate(port, baud, tx_probe=False):
    dev = serial.Serial(port, baudrate=baud, timeout=0.05, dsrdtr=False)
    dev.rts = False
    dev.dtr = False
    try:
        dev.reset_input_buffer()
        handle = dev._port_handle
        rows = []
        got = b''
        deadline = time.time() + 2.5
        next_tx = time.time() + 0.4
        while time.time() < deadline:
            if tx_probe and time.time() >= next_tx:
                dev.write(b'\r')
                next_tx += 0.7
            ok, drv_err, f, inq = flags_for(handle)
            if inq:
                got += dev.read(inq)
            rows.append((ok, drv_err, f, inq))
            time.sleep(0.25)
        return rows, got
    finally:
        dev.close()


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        return 2
    port = sys.argv[1]
    rates = [int(r) for r in sys.argv[2:]]
    for baud in rates:
        print(f'== {baud} baud (tx=CR probe) ==')
        try:
            rows, got = probe_rate(port, baud, tx_probe=True)
        except Exception as exc:
            print('  open failed:', exc)
            continue
        for ok, drv_err, f, inq in rows:
            if inq or f:
                print(f'  ClearCommError ok={ok} drvErr=0x{drv_err:08x} fFlags=0x{f:08x} '
                      f'({fmt_flags(f)}) inQue={inq}')
        framed = sum(1 for _, _, f, inq in rows if f & 0x0008)
        parity = sum(1 for _, _, f, inq in rows if f & 0x0004)
        print(f'  rx={len(got)}B hex={got[:24].hex()} CE_FRAME_seen={framed} '
              f'CE_RXPARITY_seen={parity}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
