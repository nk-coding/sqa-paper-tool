"""The few lib0 encodings (Yjs wire format) this package reads and writes by hand."""

from __future__ import annotations


class Reader:
    def __init__(self, data: bytes, pos: int = 0) -> None:
        self.data = data
        self.pos = pos

    def byte(self) -> int:
        value = self.data[self.pos]
        self.pos += 1
        return value

    def var_uint(self) -> int:
        num, shift = 0, 0
        while True:
            b = self.byte()
            num |= (b & 0x7F) << shift
            if b < 0x80:
                return num
            shift += 7

    def var_int(self) -> int:
        b = self.byte()
        num = b & 0x3F
        negative = bool(b & 0x40)
        shift = 6
        while b & 0x80:
            b = self.byte()
            num |= (b & 0x7F) << shift
            shift += 7
        return -num if negative else num

    def var_bytes(self) -> bytes:
        size = self.var_uint()
        chunk = self.data[self.pos:self.pos + size]
        self.pos += size
        return chunk

    def var_string(self) -> str:
        return self.var_bytes().decode("utf-8")

    def done(self) -> bool:
        return self.pos >= len(self.data)


def var_uint(num: int) -> bytes:
    out = bytearray()
    while num > 0x7F:
        out.append(0x80 | (num & 0x7F))
        num >>= 7
    out.append(num)
    return bytes(out)


def var_int(num: int) -> bytes:
    negative = num < 0
    num = abs(num)
    out = bytearray([(0x80 if num > 0x3F else 0) | (0x40 if negative else 0) | (num & 0x3F)])
    num >>= 6
    while num > 0:
        out.append((0x80 if num > 0x7F else 0) | (num & 0x7F))
        num >>= 7
    return bytes(out)


def var_bytes(data: bytes) -> bytes:
    return var_uint(len(data)) + data


def var_string(text: str) -> bytes:
    return var_bytes(text.encode("utf-8"))
