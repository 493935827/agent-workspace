"""Echo-vs-protocol discrimination on COM19.

For each rate: send a sequence of distinct bytes, read the response to each,
print input->response mapping. If responses vary with input -> echo; if fixed
-> protocol ACK. Read-mostly; transmits only the probe bytes listed below.
"""
import sys
import time

import serial

PROBES = [0x0D, 0x55, 0x00, 0xFF, 0x41, 0x0D]  # last one repeats CR: 1:1 or 1:cmd?
READ_WINDOW = 0.35


def probe_rate(port, baud):
    dev = serial.Serial(port, baudrate=baud, timeout=0.05, dsrdtr=False)
    dev.rts = False
    dev.dtr = False
    try:
        dev.reset_input_buffer()
        results = []
        for value in PROBES:
            dev.write(bytes([value]))
            deadline = time.time() + READ_WINDOW
            got = b''
            while time.time() < deadline:
                chunk = dev.read(64)
                if chunk:
                    got += chunk
            results.append((value, got))
        return results
    finally:
        dev.close()


def main():
    port = sys.argv[1]
    rates = [int(r) for r in sys.argv[2:]]
    for baud in rates:
        try:
            results = probe_rate(port, baud)
        except Exception as exc:
            print(f'== {baud}: open failed: {exc}')
            continue
        parts = ['%02X->%s' % (v, r.hex() if r else '-') for v, r in results]
        total = sum(len(r) for _, r in results)
        print(f'== {baud}: total_rx={total}B  ' + '  '.join(parts))
    return 0


if __name__ == '__main__':
    sys.exit(main())
