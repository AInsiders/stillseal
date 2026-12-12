"""Public-key QR parts scale with the key and stay scannable."""

from base64 import b64decode, urlsafe_b64encode
import hashlib
import os
from pathlib import Path
import struct
import sys
import tempfile
import unittest
import zlib

import qrcode

SOURCE = Path(__file__).resolve().parents[1]
REPO = SOURCE.parents[1]
SDK = REPO / "sdk"
sys.path[:0] = [str(SDK), str(SOURCE)]

from stillseal import archive  # noqa: E402
from stillseal.service import (  # noqa: E402
    Service,
    VaultError,
    _Q_ALPHA,
    _dwell,
    qr_parts,
    qr_read,
)
from stillseal_sdk import SdkError  # noqa: E402
from stillseal_sdk import qr_parts as sdk_parts  # noqa: E402
from stillseal_sdk import qr_read as sdk_read  # noqa: E402

PASSWORD = "fixture-only spruce opal 297"


def _legacy(key):
    encoded = urlsafe_b64encode(key).decode("ascii").rstrip("=")
    chunks = [encoded[i:i + 850] for i in range(0, len(encoded), 850)]
    digest = hashlib.sha256(key).hexdigest().upper()
    return [f"Stillseal-Public/1/{digest}/{index}/{len(chunks)}/{chunk}"
            for index, chunk in enumerate(chunks, 1)]


def _png_rows(raw):
    if not raw.startswith(b"\x89PNG\r\n\x1a\n"):
        raise AssertionError("not a png")
    pos, width, blob = 8, None, b""
    while pos < len(raw):
        length = int.from_bytes(raw[pos:pos + 4], "big")
        kind = raw[pos + 4:pos + 8]
        data = raw[pos + 8:pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, depth, color = struct.unpack(">IIBB", data[:10])
            if (depth, color, width) != (8, 0, height):
                raise AssertionError((depth, color, width, height))
        elif kind == b"IDAT":
            blob += data
        elif kind == b"IEND":
            break
    rows = zlib.decompress(blob)
    stride = width + 1
    if len(rows) != stride * width:
        raise AssertionError("truncated png")
    pixels = []
    for y in range(width):
        if rows[y * stride] != 0:
            raise AssertionError("unexpected png filter")
        pixels.append(rows[y * stride + 1:(y + 1) * stride])
    return pixels


class PublicKeyQr(unittest.TestCase):
    def test_capacity_table_matches_qrcode(self):
        for version, cap in _Q_ALPHA.items():
            sample = ("AB" * ((cap + 1) // 2))[:cap]
            code = qrcode.QRCode(error_correction=qrcode.ERROR_CORRECT_Q, border=4)
            code.add_data(sample)
            code.make(fit=True)
            self.assertEqual(code.version, version)
            code = qrcode.QRCode(error_correction=qrcode.ERROR_CORRECT_Q, border=4)
            code.add_data(sample + "C")
            code.make(fit=True)
            self.assertEqual(code.version, version + 1)

    def test_part_count_follows_key_length(self):
        sizes = [1, 32, 500, 2000, 5870, 12000, 16384]
        counts = []
        for size in sizes:
            key = bytes((size + index) % 256 for index in range(size))
            parts = qr_parts(key)
            counts.append(len(parts))
            self.assertEqual(qr_read(parts), key)
            self.assertEqual(qr_read(list(reversed(parts)) + parts), key)
            self.assertLessEqual(len(parts), 99)
            self.assertTrue(all(part.startswith("STILLSEAL-PUBLIC/2/") for part in parts))
        self.assertEqual(counts, sorted(counts))
        self.assertLess(counts[0], counts[-1])
        short = qr_parts(b"\x01" * 500)
        other = qr_parts(b"\x02" * 500)
        self.assertEqual(len(short), len(other))
        self.assertNotEqual(short, other)

    def test_app_and_sdk_emit_the_same_parts(self):
        for size in (1, 32, 400, 5870, 16384):
            key = bytes((size * 3 + index) % 256 for index in range(size))
            self.assertEqual(qr_parts(key), sdk_parts(key))
            self.assertEqual(sdk_read(qr_parts(key)), key)

    def test_legacy_version_one_parts_still_read(self):
        key = os.urandom(2000)
        parts = _legacy(key)
        self.assertGreater(len(parts), 1)
        self.assertEqual(qr_read(list(reversed(parts))), key)
        self.assertEqual(sdk_read(parts), key)
        with self.assertRaises(VaultError):
            qr_read(parts[:-1])

    def test_rejects_mixed_incomplete_and_oversized_keys(self):
        first = qr_parts(b"\x11" * 80)
        second = qr_parts(b"\x22" * 80)
        with self.assertRaisesRegex(VaultError, "same key"):
            qr_read([first[0], second[0]])
        conflict = first[0][:-1] + ("A" if first[0][-1] != "A" else "B")
        with self.assertRaisesRegex(VaultError, "same key"):
            qr_read(first + [conflict])
        with self.assertRaisesRegex(VaultError, "Provide"):
            qr_parts(b"")
        with self.assertRaisesRegex(VaultError, "Provide"):
            qr_parts(b"x" * 16385)
        with self.assertRaisesRegex(SdkError, "Provide"):
            sdk_parts(b"")
        with self.assertRaises(VaultError):
            qr_read(["not-a-stillseal-qr"])
        with self.assertRaises(SdkError):
            sdk_read(["not-a-stillseal-qr"])

    def test_real_identity_is_black_on_white_and_version_capped(self):
        root = tempfile.TemporaryDirectory(prefix="stillseal-qr-")
        self.addCleanup(root.cleanup)
        service = Service(Path(root.name) / "vault")
        service.run("createVault", {"password": PASSWORD})
        self.addCleanup(service.vault.lock)
        ident = service.run("generateKey", {"name": "QR"})
        public = service.vault.public(ident)
        parts = qr_parts(public)
        self.assertEqual(qr_read(list(reversed(parts))), public)
        self.assertEqual(sdk_parts(public), parts)
        self.assertGreater(len(parts), 10)
        self.assertLess(len(parts), 50)
        versions = []
        for part in parts:
            code = qrcode.QRCode(error_correction=qrcode.ERROR_CORRECT_Q, border=4)
            code.add_data(part)
            code.make(fit=True)
            versions.append(code.version)
            self.assertLessEqual(code.version, 13, part[:48])
        self.assertEqual(max(versions), 13)
        shown = service.run("showQR", {"id": ident})
        self.assertEqual(shown["parts"], len(parts))
        self.assertEqual(len(shown["images"]), len(parts))
        self.assertEqual(shown["interval"], _dwell(13))
        self.assertEqual(_dwell(8), 220)
        self.assertEqual(_dwell(13), 280)
        self.assertEqual(_dwell(14), 360)
        raw = b64decode(shown["images"][0].split(",", 1)[1])
        pixels = _png_rows(raw)
        self.assertEqual(pixels[0][:24], b"\xff" * 24)
        self.assertEqual(pixels[24][24], 0)
        self.assertIn(0, pixels[len(pixels) // 2])

    def test_largest_vault_key_still_fits(self):
        key = bytes((index * 17) % 256 for index in range(16384))
        parts = qr_parts(key)
        self.assertEqual(qr_read(parts), key)
        self.assertLessEqual(len(parts), 99)
        longest = max(parts, key=len)
        code = qrcode.QRCode(error_correction=qrcode.ERROR_CORRECT_Q, border=4)
        code.add_data(longest)
        code.make(fit=True)
        self.assertLessEqual(code.version, 14)


if __name__ == "__main__":
    unittest.main()
