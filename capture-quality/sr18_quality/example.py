"""Generate artificial reader fixtures in memory. Never transmit these bytes."""

import struct


def polynomial(data):
    """Slow reference implementation independent of the reader."""
    value = 0xFFFFFFFF
    for octet in data:
        value ^= octet << 24
        for _ in range(8):
            value = ((value << 1) ^ (0x04C11DB7 if value & 0x80000000 else 0)) & 0xFFFFFFFF
    return struct.pack("<I", value)


def packet(kind, seq=0, usec=0, angle=0, state=0, faults=0, code=0, padded=True, zero=False):
    if kind == "status":
        b = bytearray(37)
        b[:2] = b"\xee\xdd"
        b[3:9] = bytes([0, 0, 0, 1, 1, 120])
        struct.pack_into("<I", b, 9, usec)
        b[13], b[14] = state << 5, faults << 4
        struct.pack_into("<H", b, 15, code)
        return bytes(b) + polynomial(b[13:])
    tag, length = {"cloud": (0, 83), "imu": (1, 30), "multi": (11, 528)}[kind]
    b = bytearray(length)
    b[:2], b[5] = b"\xee\xff", tag
    sec, us = divmod(usec, 1000000)
    b[6:12] = bytes([sec % 60, (sec // 60) % 60, (sec // 3600) % 24, 1, 1, 120])
    struct.pack_into("<I", b, 12, us)
    struct.pack_into("<H", b, len(b) - 2, seq & 65535)
    if kind == "cloud":
        struct.pack_into("<H", b, 16, angle)
        if not zero:
            b[18:72] = struct.pack("<HB", 1000, 25) * 18
    return bytes(b) + polynomial(b + (bytes(-len(b) % 4) if padded else b""))


def synthetic(steps=600):
    """Two measured turns with one 17-step angular deficit and one omitted IMU."""
    yield packet("status", usec=0)
    seq = 65510
    for i in range(2 * steps + 2):
        if i % 15 == 0 and i != 45:
            yield packet("imu", i // 15, round(i * 1000 / 3))
        if not 75 <= i < 92:
            yield packet("cloud", seq, round(i * 1000 / 3), ((i - 1) % steps) * (36000 // steps))
            seq += 1
    yield packet("status", usec=round((steps * 2 + 1) * 1000 / 3))
