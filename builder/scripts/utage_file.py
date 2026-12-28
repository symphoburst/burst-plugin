""















import struct
import sys
from pathlib import Path

KEY = b"SampleSecretKey"


def crypt(data, key=KEY):
    b = bytearray(data)
    n = len(key)
    for i in range(len(b)):
        k = key[i % n]
        if b[i] and b[i] != k:
            b[i] ^= k
    return bytes(b)


def decompress(d):
    size = struct.unpack_from("<I", d, 0)[0]
    out = bytearray()
    i, n = 4, len(d)
    while i < n:
        c = d[i]
        i += 1
        if c < 0x80:
            out += d[i:i + c + 1]
            i += c + 1
        else:
            length = (c & 0x0F) + 3
            dist = ((((c >> 4) & 7) << 8) | d[i]) + 1
            i += 1
            start = len(out) - dist
            if start < 0:
                raise ValueError("back-reference before start of output")
            for k in range(length):
                out.append(out[start + k])
    if len(out) != size:
        raise ValueError(f"decompressed {len(out)} bytes, header says {size}")
    return bytes(out)


def compress_literal(raw):
    out = bytearray(struct.pack("<I", len(raw)))
    for i in range(0, len(raw), 128):
        chunk = raw[i:i + 128]
        out.append(len(chunk) - 1)
        out += chunk
    return bytes(out)


def decode_tsv(data):
    ""
    return decompress(crypt(data))


def encode_tsv(raw):
    ""
    return crypt(compress_literal(raw))


def main(argv):
    if len(argv) == 3 and argv[1] == "decode":
        sys.stdout.buffer.write(decode_tsv(Path(argv[2]).read_bytes()))
        return 0
    if len(argv) == 3 and argv[1] == "roundtrip":
        ok = bad = 0
        for p in sorted(Path(argv[2]).rglob("*.tsv.utage")):
            raw = decode_tsv(p.read_bytes())
            if decode_tsv(encode_tsv(raw)) == raw:
                ok += 1
            else:
                bad += 1
                print("MISMATCH", p)
        print(f"round trip: {ok} ok, {bad} mismatched")
        return 1 if bad else 0
    print(__doc__)
    return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
