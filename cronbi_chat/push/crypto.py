"""Web Push without a new package: RFC 8291 for the content, RFC 8292 for the sender.

Only the browser can read the content. The push service in between sees its size and nothing else.
"""

from __future__ import annotations

import base64
import os
import time
from urllib.parse import urlparse

import jwt
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

CURVE = ec.SECP256R1()
RECORD_SIZE = 4096
# One record holds the text, one closing byte and the 16 bytes of the seal.
MAX_CONTENT_BYTES = 3000
VAPID_SECONDS = 12 * 60 * 60


def encode(value: bytes) -> str:
	return base64.urlsafe_b64encode(value).decode().rstrip("=")


def decode(value: str) -> bytes:
	return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))


def new_key_pair() -> tuple[str, str]:
	private = ec.generate_private_key(CURVE)
	return encode(_point(private.public_key())), encode(private.private_numbers().private_value.to_bytes(32, "big"))


def private_key(value: str) -> ec.EllipticCurvePrivateKey:
	return ec.derive_private_key(int.from_bytes(decode(value), "big"), CURVE)


def browser_key(value: str) -> ec.EllipticCurvePublicKey:
	"""Raises ValueError for anything that is not a point of the curve."""
	return ec.EllipticCurvePublicKey.from_encoded_point(CURVE, decode(value))


def encrypt(content: bytes, p256dh: str, auth: str, *, salt: bytes | None = None, sender=None) -> bytes:
	"""`salt` and `sender` are fixed by the test with the example of the RFC only."""
	if len(content) > MAX_CONTENT_BYTES:
		raise ValueError("The content is too long for one push message")
	salt = salt or os.urandom(16)
	sender = sender or ec.generate_private_key(CURVE)
	receiver = browser_key(p256dh)
	sender_point = _point(sender.public_key())
	secret = _derive(
		sender.exchange(ec.ECDH(), receiver),
		decode(auth),
		b"WebPush: info\0" + _point(receiver) + sender_point,
		32,
	)
	key = _derive(secret, salt, b"Content-Encoding: aes128gcm\0", 16)
	nonce = _derive(secret, salt, b"Content-Encoding: nonce\0", 12)
	header = salt + RECORD_SIZE.to_bytes(4, "big") + bytes([len(sender_point)]) + sender_point
	return header + AESGCM(key).encrypt(nonce, content + b"\x02", None)


def vapid_header(endpoint: str, public: str, private: str, contact: str) -> str:
	parsed = urlparse(endpoint)
	claims = {"aud": f"{parsed.scheme}://{parsed.netloc}", "exp": int(time.time()) + VAPID_SECONDS, "sub": contact}
	return f"vapid t={jwt.encode(claims, private_key(private), algorithm='ES256')}, k={public}"


def _point(key: ec.EllipticCurvePublicKey) -> bytes:
	return key.public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)


def _derive(secret: bytes, salt: bytes, info: bytes, length: int) -> bytes:
	return HKDF(algorithm=hashes.SHA256(), length=length, salt=salt, info=info).derive(secret)
