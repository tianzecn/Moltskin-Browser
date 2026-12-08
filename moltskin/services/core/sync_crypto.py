"""Client-side keys and encryption for account sync.

The sync server never receives the password or any key that can decrypt data; it
stores only the values this module produces as ciphertext or wrapped keys.

Key hierarchy::

    password --Argon2id(salt)--> master key --HKDF--> auth key  (sent to the server, which hashes it)
                                            \\--HKDF--> wrap key  (stays on the device)
    wrap key      wraps the account key     (random, one per account)
    recovery code wraps the account key too (so a forgotten password is recoverable)
    account key   wraps the X25519 private key (its public key lets others share team keys)
    account key   wraps each workspace key it created (personal space, teams it created)
    public key    receives a sealed workspace key when an admin adds the account to a team
    workspace key wraps each profile key    (random, one per synced profile)
    profile key   encrypts the profile's metadata and data blob

Changing the password only re-wraps the account key; no profile data is re-encrypted.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass
import json
import os
import secrets
import struct
from typing import Any, BinaryIO

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey, X25519PublicKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from cryptography.hazmat.primitives.kdf.hkdf import HKDF

KEY_BYTES = 32
NONCE_BYTES = 12
TAG_BYTES = 16
BLOB_MAGIC = b"MSK1"
BLOB_CHUNK_BYTES = 4 * 1024 * 1024
MAX_BLOB_CHUNK_BYTES = 64 * 1024 * 1024
DEFAULT_KDF = {"alg": "argon2id", "memory_kib": 65536, "iterations": 3, "lanes": 4}
RECOVERY_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class SyncCryptoError(Exception):
    """Wrong password or recovery code, or data that was tampered with or truncated."""


def b64(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def unb64(data: str) -> bytes:
    return base64.b64decode(data, validate=True)


def new_key() -> bytes:
    return secrets.token_bytes(KEY_BYTES)


def new_kdf_params() -> dict[str, Any]:
    return {**DEFAULT_KDF, "salt": b64(secrets.token_bytes(16))}


def _hkdf(material: bytes, info: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=KEY_BYTES, salt=None, info=info).derive(material)


@dataclass(frozen=True)
class LoginKeys:
    auth_key: bytes
    wrap_key: bytes


def _checked_kdf(kdf: dict[str, Any]) -> tuple[bytes, int, int, int]:
    """Reject parameters a hostile server could send to weaken the password hash or exhaust memory."""
    try:
        if kdf.get("alg") != "argon2id":
            raise SyncCryptoError(f"unsupported key derivation: {kdf.get('alg')}")
        salt = unb64(kdf["salt"])
        memory, iterations, lanes = int(kdf["memory_kib"]), int(kdf["iterations"]), int(kdf["lanes"])
    except (KeyError, TypeError, ValueError) as exc:
        raise SyncCryptoError("key derivation parameters are malformed") from exc
    if len(salt) < 16 or not (19456 <= memory <= 1048576 and 2 <= iterations <= 20 and 1 <= lanes <= 16):
        raise SyncCryptoError("key derivation parameters are outside the accepted range")
    return salt, memory, iterations, lanes


def derive_login_keys(password: str, kdf: dict[str, Any]) -> LoginKeys:
    salt, memory, iterations, lanes = _checked_kdf(kdf)
    master = Argon2id(
        salt=salt, length=KEY_BYTES, iterations=iterations, lanes=lanes, memory_cost=memory,
    ).derive(password.encode("utf-8"))
    return LoginKeys(_hkdf(master, b"moltskin-sync auth"), _hkdf(master, b"moltskin-sync wrap"))


def new_recovery_code() -> str:
    """26 characters from a 32-symbol alphabet (130 bits), grouped for reading aloud."""
    chars = "".join(secrets.choice(RECOVERY_ALPHABET) for _ in range(26))
    return "-".join(chars[i:i + 5] for i in range(0, 26, 5))


def derive_recovery_keys(code: str) -> LoginKeys:
    normalized = "".join(ch for ch in code.upper() if ch.isalnum())
    if len(normalized) != 26 or any(ch not in RECOVERY_ALPHABET for ch in normalized):
        raise SyncCryptoError("恢复码格式不正确")
    material = normalized.encode("ascii")
    return LoginKeys(_hkdf(material, b"moltskin-sync recovery auth"), _hkdf(material, b"moltskin-sync recovery wrap"))


def wrap(key: bytes, plaintext: bytes, purpose: str) -> str:
    nonce = os.urandom(NONCE_BYTES)
    return b64(nonce + AESGCM(key).encrypt(nonce, plaintext, purpose.encode("utf-8")))


def unwrap(key: bytes, wrapped: str, purpose: str) -> bytes:
    raw = unb64(wrapped)
    try:
        return AESGCM(key).decrypt(raw[:NONCE_BYTES], raw[NONCE_BYTES:], purpose.encode("utf-8"))
    except InvalidTag as exc:
        raise SyncCryptoError("密钥或密码不正确，或数据已损坏") from exc


ACCOUNT_KEY = "account-key"
WORKSPACE_KEY = "workspace-key"
PRIVATE_KEY = "private-key"


def workspace_key_purpose(workspace_id: str) -> str:
    """Purpose for a team key sealed to a member; binds it to the team it opens."""
    return f"workspace-key:{workspace_id}"


def new_keypair(account_key: bytes) -> dict[str, str]:
    """An X25519 key pair as the server stores it: the public key, and the private key wrapped by the account key."""
    private = X25519PrivateKey.generate()
    return {
        "public_key": b64(private.public_key().public_bytes_raw()),
        "wrapped_private_key": wrap(account_key, private.private_bytes_raw(), PRIVATE_KEY),
    }


def unwrap_private_key(account_key: bytes, wrapped: str) -> bytes:
    return unwrap(account_key, wrapped, PRIVATE_KEY)


def _seal_key(shared: bytes, ephemeral: bytes, recipient: bytes) -> bytes:
    return HKDF(algorithm=hashes.SHA256(), length=KEY_BYTES, salt=ephemeral + recipient,
                info=b"moltskin-sync seal").derive(shared)


def seal(public_key: str, plaintext: bytes, purpose: str) -> str:
    """Encrypt for the holder of ``public_key`` (ephemeral X25519, HKDF-SHA256, AES-GCM)."""
    try:
        recipient = unb64(public_key)
        peer = X25519PublicKey.from_public_bytes(recipient)
    except ValueError as exc:
        raise SyncCryptoError("对方的公钥格式不正确") from exc
    ephemeral = X25519PrivateKey.generate()
    ephemeral_public = ephemeral.public_key().public_bytes_raw()
    key = _seal_key(ephemeral.exchange(peer), ephemeral_public, recipient)
    nonce = os.urandom(NONCE_BYTES)
    return b64(ephemeral_public + nonce + AESGCM(key).encrypt(nonce, plaintext, purpose.encode("utf-8")))


def open_sealed(private_key: bytes, sealed: str, purpose: str) -> bytes:
    raw = unb64(sealed)
    if len(raw) < KEY_BYTES + NONCE_BYTES + TAG_BYTES:
        raise SyncCryptoError("密钥数据不完整")
    try:
        private = X25519PrivateKey.from_private_bytes(private_key)
        ephemeral_public = raw[:KEY_BYTES]
        shared = private.exchange(X25519PublicKey.from_public_bytes(ephemeral_public))
    except ValueError as exc:
        raise SyncCryptoError("密钥数据不正确") from exc
    key = _seal_key(shared, ephemeral_public, private.public_key().public_bytes_raw())
    nonce = raw[KEY_BYTES:KEY_BYTES + NONCE_BYTES]
    try:
        return AESGCM(key).decrypt(nonce, raw[KEY_BYTES + NONCE_BYTES:], purpose.encode("utf-8"))
    except InvalidTag as exc:
        raise SyncCryptoError("密钥或密码不正确，或数据已损坏") from exc


def profile_key_purpose(profile_id: str) -> str:
    return f"profile-key:{profile_id}"


def encrypt_meta(profile_key: bytes, profile_id: str, meta: dict[str, Any]) -> str:
    return wrap(profile_key, json.dumps(meta, ensure_ascii=False).encode("utf-8"), f"meta:{profile_id}")


def decrypt_meta(profile_key: bytes, profile_id: str, blob: str) -> dict[str, Any]:
    return json.loads(unwrap(profile_key, blob, f"meta:{profile_id}"))


def _chunk_aad(profile_id: str, index: int, final: bool) -> bytes:
    return b"moltskin-blob\0" + profile_id.encode("utf-8") + struct.pack(">QB", index, int(final))


def encrypt_stream(profile_key: bytes, profile_id: str, source: BinaryIO, target: BinaryIO,
                   chunk_bytes: int = BLOB_CHUNK_BYTES) -> None:
    """Encrypt in fixed-size chunks so large snapshots never sit in memory at once.

    Each chunk's associated data carries its index and whether it is the last one, so
    reordering, dropping or truncating chunks fails to decrypt.
    """
    aead = AESGCM(profile_key)
    target.write(BLOB_MAGIC + struct.pack(">I", chunk_bytes))
    index = 0
    current = source.read(chunk_bytes)
    while True:
        following = source.read(chunk_bytes) if current else b""
        final = not following
        nonce = os.urandom(NONCE_BYTES)
        target.write(nonce + aead.encrypt(nonce, current, _chunk_aad(profile_id, index, final)))
        if final:
            return
        index += 1
        current = following


def decrypt_stream(profile_key: bytes, profile_id: str, source: BinaryIO, target: BinaryIO) -> None:
    header = source.read(len(BLOB_MAGIC) + 4)
    if len(header) != len(BLOB_MAGIC) + 4 or not header.startswith(BLOB_MAGIC):
        raise SyncCryptoError("不是 Moltskin 同步数据")
    (chunk_bytes,) = struct.unpack(">I", header[len(BLOB_MAGIC):])
    # The header is not authenticated; bound it so a hostile server cannot force huge reads.
    if not 1 <= chunk_bytes <= MAX_BLOB_CHUNK_BYTES:
        raise SyncCryptoError("同步数据格式不正确")
    block = NONCE_BYTES + chunk_bytes + TAG_BYTES
    aead = AESGCM(profile_key)
    index = 0
    current = source.read(block)
    if not current:
        raise SyncCryptoError("同步数据不完整")
    while current:
        following = source.read(block)
        try:
            plain = aead.decrypt(current[:NONCE_BYTES], current[NONCE_BYTES:],
                                 _chunk_aad(profile_id, index, not following))
        except InvalidTag as exc:
            raise SyncCryptoError("同步数据已损坏或不完整") from exc
        target.write(plain)
        index += 1
        current = following


@dataclass(frozen=True)
class NewAccount:
    """Everything a client creates when registering; ``request`` is what the server receives."""

    account_key: bytes
    recovery_code: str
    request: dict[str, Any]


def new_account(password: str) -> NewAccount:
    kdf = new_kdf_params()
    login = derive_login_keys(password, kdf)
    recovery_code = new_recovery_code()
    recovery = derive_recovery_keys(recovery_code)
    account_key = new_key()
    workspace_key = new_key()
    return NewAccount(
        account_key=account_key,
        recovery_code=recovery_code,
        request={
            "kdf": kdf,
            "auth_key": b64(login.auth_key),
            "wrapped_account_key": wrap(login.wrap_key, account_key, ACCOUNT_KEY),
            "recovery_auth_key": b64(recovery.auth_key),
            "recovery_wrapped_key": wrap(recovery.wrap_key, account_key, ACCOUNT_KEY),
            "wrapped_workspace_key": wrap(account_key, workspace_key, WORKSPACE_KEY),
            "keypair": new_keypair(account_key),
        },
    )


def rewrap_password(account_key: bytes, new_password: str) -> dict[str, Any]:
    """Credentials for a new password; the account key and all data stay the same."""
    kdf = new_kdf_params()
    login = derive_login_keys(new_password, kdf)
    return {"kdf": kdf, "auth_key": b64(login.auth_key), "wrapped_account_key": wrap(login.wrap_key, account_key, ACCOUNT_KEY)}
