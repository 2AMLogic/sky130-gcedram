"""Shared stdlib GDSII record reader for the layout/ evidence scripts."""
from __future__ import annotations

import struct


class GdsError(ValueError):
    pass


def gds_real(b: bytes) -> float:
    """GDSII 8-byte excess-64 real."""
    sign = -1.0 if b[0] & 0x80 else 1.0
    mant = int.from_bytes(b[1:], "big") / float(1 << 56)
    return sign * mant * 16.0 ** ((b[0] & 0x7F) - 64)


def gds_dbu_um(units_body: bytes) -> float:
    """Database unit in user units (um) from a UNITS body: two 8-byte excess-64
    reals, (db/user, db/m); raise GdsError unless the body is exactly 16 bytes."""
    if len(units_body) != 16:
        raise GdsError(f"malformed UNITS record: {len(units_body)} bytes, expected 16")
    return gds_real(units_body[8:16]) * 1e6


def gds_xy(xy_body: bytes) -> list[tuple[int, int]]:
    """(x, y) vertices from an XY body of 4-byte big-endian signed int pairs;
    raise GdsError on an empty body or a length that is not a multiple of 8."""
    if len(xy_body) < 8 or len(xy_body) % 8:
        raise GdsError(f"malformed XY record: {len(xy_body)} bytes, expected a non-empty multiple of 8")
    vals = struct.unpack(f">{len(xy_body) // 4}i", xy_body)
    return list(zip(vals[0::2], vals[1::2]))


def gds_records(data: bytes):
    """Yield (record type, data type, body); raise GdsError on a malformed stream."""
    i, n = 0, len(data)
    while i < n:
        if i + 4 > n:
            raise GdsError(f"truncated record header at byte {i}")
        length, rtype, dtype = struct.unpack(">HBB", data[i:i + 4])
        if length < 4 or i + length > n:
            raise GdsError(f"bad record length {length} at byte {i}")
        yield rtype, dtype, data[i + 4:i + length]
        i += length
        if rtype == 0x04:  # ENDLIB
            rest = data[i:]
            if rest.strip(b"\x00"):
                raise GdsError(f"non-padding bytes after ENDLIB at byte {i}")
            return
    raise GdsError("no ENDLIB record")
