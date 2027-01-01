"""Read the signing-certificate SHA-256 from an APK.

Release APKs from Shizuku Next use the APK Signature Scheme v2 block and are
not signed as JAR files, so this reads the signing block rather than META-INF.
"""

from __future__ import annotations

import hashlib
import struct
from pathlib import Path

APK_SIG_BLOCK_MAGIC = b"APK Sig Block 42"
SIG_SCHEME_IDS = (
    0x7109871A,  # v2
    0xF05368C0,  # v3
    0x1B93AD61,  # v3.1
)


class ApkCertError(ValueError):
    pass


def _u32(data: bytes, offset: int) -> int:
    return struct.unpack_from("<I", data, offset)[0]


def _u64(data: bytes, offset: int) -> int:
    return struct.unpack_from("<Q", data, offset)[0]


def _find_eocd(data: bytes) -> int:
    max_comment = min(len(data), 22 + 65535)
    for size in range(22, max_comment + 1):
        offset = len(data) - size
        if data[offset : offset + 4] != b"PK\x05\x06":
            continue
        comment_len = struct.unpack_from("<H", data, offset + 20)[0]
        if offset + 22 + comment_len == len(data):
            return offset
    raise ApkCertError("APK is missing a ZIP end-of-central-directory record")


def _length_prefixed(buf: bytes, offset: int) -> tuple[bytes, int]:
    if offset + 4 > len(buf):
        raise ApkCertError("Truncated length-prefixed field in APK signing block")
    size = _u32(buf, offset)
    start = offset + 4
    end = start + size
    if end > len(buf):
        raise ApkCertError("Truncated length-prefixed field in APK signing block")
    return buf[start:end], end


def _certs_from_scheme_block(value: bytes) -> list[bytes]:
    signers, _ = _length_prefixed(value, 0)
    certs: list[bytes] = []
    offset = 0
    while offset < len(signers):
        signer, offset = _length_prefixed(signers, offset)
        signed_data, _ = _length_prefixed(signer, 0)
        cursor = 0
        _, cursor = _length_prefixed(signed_data, cursor)  # digests
        cert_seq, cursor = _length_prefixed(signed_data, cursor)
        cert_off = 0
        while cert_off < len(cert_seq):
            cert, cert_off = _length_prefixed(cert_seq, cert_off)
            certs.append(cert)
    return certs


def apk_signer_sha256(path: Path) -> str:
    data = path.read_bytes()
    eocd = _find_eocd(data)
    cd_offset = _u32(data, eocd + 16)
    if cd_offset < 24 or cd_offset > len(data):
        raise ApkCertError(f"{path} has an invalid central-directory offset")
    footer = cd_offset - 24
    if data[footer + 8 : footer + 24] != APK_SIG_BLOCK_MAGIC:
        raise ApkCertError(f"{path} has no APK Signing Block")
    block_size = _u64(data, footer)
    block_start = cd_offset - block_size - 8
    if block_start < 0 or _u64(data, block_start) != block_size:
        raise ApkCertError(f"{path} has a corrupt APK Signing Block")
    pairs = data[block_start + 8 : footer]
    offset = 0
    certs: list[bytes] = []
    while offset + 8 <= len(pairs):
        pair_len = _u64(pairs, offset)
        if pair_len < 4 or offset + 8 + pair_len > len(pairs):
            raise ApkCertError(f"{path} has a corrupt APK Signing Block pair")
        pair_id = _u32(pairs, offset + 8)
        value = pairs[offset + 12 : offset + 8 + pair_len]
        if pair_id in SIG_SCHEME_IDS:
            certs.extend(_certs_from_scheme_block(value))
        offset += 8 + pair_len
    if not certs:
        raise ApkCertError(f"{path} has no APK Signature Scheme v2/v3 certificates")
    return hashlib.sha256(certs[0]).hexdigest()
