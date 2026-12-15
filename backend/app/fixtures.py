"""Deterministic non-patient PNGs. No real-person pixels or metadata."""
import struct
import zlib
from hashlib import sha256

def png(mode):
    n = 40
    def pixel(x,y):
        if mode == "dark":
            return (4, 4, 4)
        d = (x-19.5)**2 / 17**2 + (y-19.5)**2 / 10**2
        if mode == "high" and (x-23)**2 + (y-21)**2 < 24:
            return (240, 219, 209)
        return (185, 72, 86) if d < 1 else (248, 207, 193)
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data) & 0xFFFFFFFF))
    raw = b"".join(b"\x00" + bytes(c for x in range(n) for c in pixel(x,y)) for y in range(n))
    # Stored DEFLATE block keeps fixture bytes identical across zlib versions.
    size = len(raw)
    stream = (b"\x78\x01\x01" + struct.pack("<HH", size, size ^ 0xFFFF) + raw
              + struct.pack(">I", zlib.adler32(raw) & 0xFFFFFFFF))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", n,n,8,2,0,0,0))
            + chunk(b"IDAT", stream) + chunk(b"IEND", b""))

SYNTHETIC = {sha256(png(mode)).hexdigest(): mode for mode in ("normal", "dark", "high")}
