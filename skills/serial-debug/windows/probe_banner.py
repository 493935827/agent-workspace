"""Capture the board's reset banner at candidate rates.

Per rate: open COM19, pulse DTR/RTS low->high (common reset wirings), capture
~3.5s of RX, print hex + ASCII preview. The rate where the banner reads as
text is the device's true baud. Read-mostly; only toggles modem lines.
"""
import string
import sys
import time

import serial

PRINTABLE = set(string.printable)


def capture(dev, seconds):
    got = b''
    deadline = time.time() + seconds
    while time.time() < deadline:
        chunk = dev.read(4096)
        if chunk:
            got += chunk
    return got


def preview(data):
    text = ''.join(chr(b) if chr(b) in PRINTABLE and chr(b) not in '\x0b\x0c' else '.'
                   for b in data[:120])
    return text


def main():
    port = sys.argv[1]
    rates = [int(r) for r in sys.argv[2:]]
    for baud in rates:
        try:
            dev = serial.Serial(port, baudrate=baud, timeout=0.05, dsrdtr=False)
        except Exception as exc:
            print(f'== {baud}: open failed: {exc}')
            continue
        try:
            dev.rts = False
            dev.dtr = False
            time.sleep(0.15)
            dev.rts = True
            dev.dtr = True
            time.sleep(0.15)
            dev.rts = False
            dev.dtr = False
            data = capture(dev, 3.5)
        finally:
            dev.close()
        print(f'== {baud}: rx={len(data)}B')
        if data:
            print('   hex :', data[:96].hex())
            print('   txt :', preview(data))
    return 0


if __name__ == '__main__':
    sys.exit(main())
