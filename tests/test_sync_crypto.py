"""Client-side sync encryption: key wrapping, recovery codes, password changes and blob integrity."""

import io
import os

import pytest

from moltskin.services.core import sync_crypto as crypto


def test_new_account_keys_open_with_the_password_and_the_recovery_code():
    account = crypto.new_account("correct horse battery staple")
    request = account.request
    login = crypto.derive_login_keys("correct horse battery staple", request["kdf"])
    assert crypto.b64(login.auth_key) == request["auth_key"]
    assert crypto.unwrap(login.wrap_key, request["wrapped_account_key"], crypto.ACCOUNT_KEY) == account.account_key

    typed = account.recovery_code.lower().replace("-", " ")
    recovery = crypto.derive_recovery_keys(typed)
    assert crypto.b64(recovery.auth_key) == request["recovery_auth_key"]
    assert crypto.unwrap(recovery.wrap_key, request["recovery_wrapped_key"], crypto.ACCOUNT_KEY) == account.account_key
    workspace_key = crypto.unwrap(account.account_key, request["wrapped_workspace_key"], crypto.WORKSPACE_KEY)
    assert len(workspace_key) == crypto.KEY_BYTES
    private_key = crypto.unwrap_private_key(account.account_key, request["keypair"]["wrapped_private_key"])
    sealed = crypto.seal(request["keypair"]["public_key"], b"k" * 32, "check")
    assert crypto.open_sealed(private_key, sealed, "check") == b"k" * 32

    # The server only ever receives the auth key; it must not unlock anything.
    assert login.auth_key != login.wrap_key
    with pytest.raises(crypto.SyncCryptoError):
        crypto.unwrap(login.auth_key, request["wrapped_account_key"], crypto.ACCOUNT_KEY)


def test_wrong_password_and_malformed_recovery_codes_are_rejected():
    account = crypto.new_account("right password")
    wrong = crypto.derive_login_keys("wrong password", account.request["kdf"])
    with pytest.raises(crypto.SyncCryptoError):
        crypto.unwrap(wrong.wrap_key, account.request["wrapped_account_key"], crypto.ACCOUNT_KEY)
    for code in ("too-short", "0" * 26, account.recovery_code + "A"):
        with pytest.raises(crypto.SyncCryptoError):
            crypto.derive_recovery_keys(code)


@pytest.mark.parametrize("change", [
    {"memory_kib": 1024},            # too weak: cheap to brute-force offline
    {"iterations": 1},
    {"memory_kib": 64 * 1024 * 1024},  # would exhaust memory
    {"salt": crypto.b64(b"short")},
    {"alg": "pbkdf2"},
    {"lanes": "many"},
])
def test_hostile_key_derivation_parameters_are_refused(change):
    kdf = {**crypto.new_kdf_params(), **change}
    with pytest.raises(crypto.SyncCryptoError):
        crypto.derive_login_keys("password", kdf)


def test_password_change_rewraps_the_same_account_key():
    account = crypto.new_account("old password")
    changed = crypto.rewrap_password(account.account_key, "new password")
    assert changed["kdf"]["salt"] != account.request["kdf"]["salt"]
    login = crypto.derive_login_keys("new password", changed["kdf"])
    assert crypto.unwrap(login.wrap_key, changed["wrapped_account_key"], crypto.ACCOUNT_KEY) == account.account_key


def test_profile_keys_and_metadata_are_bound_to_their_profile():
    workspace_key, profile_key = crypto.new_key(), crypto.new_key()
    wrapped = crypto.wrap(workspace_key, profile_key, crypto.profile_key_purpose("sp_one_profile"))
    assert crypto.unwrap(workspace_key, wrapped, crypto.profile_key_purpose("sp_one_profile")) == profile_key
    with pytest.raises(crypto.SyncCryptoError):
        crypto.unwrap(workspace_key, wrapped, crypto.profile_key_purpose("sp_two_profile"))
    meta = crypto.encrypt_meta(profile_key, "sp_one_profile", {"name": "TikTok 主号", "os": "macos"})
    assert crypto.decrypt_meta(profile_key, "sp_one_profile", meta) == {"name": "TikTok 主号", "os": "macos"}
    with pytest.raises(crypto.SyncCryptoError):
        crypto.decrypt_meta(profile_key, "sp_two_profile", meta)


@pytest.mark.parametrize("size", [0, 1, 999, 1000, 1001, 3000, 3500])
def test_blob_stream_round_trips_at_chunk_boundaries(size):
    key = crypto.new_key()
    data = os.urandom(size)
    sealed, restored = io.BytesIO(), io.BytesIO()
    crypto.encrypt_stream(key, "sp_one_profile", io.BytesIO(data), sealed, chunk_bytes=1000)
    if size >= 16:  # shorter random data can appear in any ciphertext by chance
        assert data not in sealed.getvalue()
    crypto.decrypt_stream(key, "sp_one_profile", io.BytesIO(sealed.getvalue()), restored)
    assert restored.getvalue() == data


def test_blob_tampering_reordering_and_truncation_are_detected():
    key = crypto.new_key()
    sealed = io.BytesIO()
    crypto.encrypt_stream(key, "sp_one_profile", io.BytesIO(os.urandom(3000)), sealed, chunk_bytes=1000)
    raw = sealed.getvalue()
    block = 12 + 1000 + 16
    header = raw[:8]
    chunks = [raw[8 + i * block: 8 + (i + 1) * block] for i in range(3)]
    for broken in (
        header + b"".join(chunks[:2]),                  # last chunk dropped
        header + chunks[1] + chunks[0] + chunks[2],     # chunks reordered
        raw[:-1] + bytes([raw[-1] ^ 1]),                # one bit flipped
        header,                                         # no chunks at all
        b"NOPE" + raw[4:],                              # wrong format
        b"MSK1" + (2**31).to_bytes(4, "big") + raw[8:],  # hostile chunk size
    ):
        with pytest.raises(crypto.SyncCryptoError):
            crypto.decrypt_stream(key, "sp_one_profile", io.BytesIO(broken), io.BytesIO())
    with pytest.raises(crypto.SyncCryptoError):
        crypto.decrypt_stream(key, "sp_two_profile", io.BytesIO(raw), io.BytesIO())


def test_a_sealed_team_key_opens_only_for_its_recipient_and_its_team():
    member_key = crypto.new_key()
    member = crypto.new_keypair(member_key)
    team_key = crypto.new_key()
    sealed = crypto.seal(member["public_key"], team_key, crypto.workspace_key_purpose("ws_team"))
    private_key = crypto.unwrap_private_key(member_key, member["wrapped_private_key"])
    assert crypto.open_sealed(private_key, sealed, crypto.workspace_key_purpose("ws_team")) == team_key
    assert crypto.seal(member["public_key"], team_key, "x") != crypto.seal(member["public_key"], team_key, "x")

    # Another account's private key, another team, or altered bytes do not open it.
    stranger = crypto.unwrap_private_key(member_key, crypto.new_keypair(member_key)["wrapped_private_key"])
    raw = bytearray(crypto.unb64(sealed))
    raw[-1] ^= 1
    for key, blob, purpose in ((stranger, sealed, crypto.workspace_key_purpose("ws_team")),
                               (private_key, sealed, crypto.workspace_key_purpose("ws_other")),
                               (private_key, crypto.b64(bytes(raw)), crypto.workspace_key_purpose("ws_team")),
                               (private_key, crypto.b64(b"short"), crypto.workspace_key_purpose("ws_team"))):
        with pytest.raises(crypto.SyncCryptoError):
            crypto.open_sealed(key, blob, purpose)
    with pytest.raises(crypto.SyncCryptoError):
        crypto.unwrap_private_key(crypto.new_key(), member["wrapped_private_key"])
    with pytest.raises(crypto.SyncCryptoError):
        crypto.seal(crypto.b64(b"not a key"), team_key, "x")
