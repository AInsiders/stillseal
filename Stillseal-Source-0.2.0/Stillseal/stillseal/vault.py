"""Password vault compatible with the compact JWE envelope in the Android app."""
from base64 import b64decode, urlsafe_b64encode
from contextlib import contextmanager, suppress
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import tempfile
import threading
import time
import unicodedata

from cryptography.hazmat.primitives.kdf.argon2 import Argon2id
from jwcrypto import jwe, jwk

from . import archive, decryption_keys, passwords

LIMIT = 16 * 1024 ** 2
PASSWORD_LIMIT = 1_000_000
FORMAT = "stillseal-vault/1"
ALGORITHMS = ("A256KW", "A256GCM")
ID = re.compile(r"[0-9A-F]{64}")
SETTINGS = "settings"
ACCENTS = ("blue", "green", "red", "purple", "pink", "orange", "yellow")
DEFAULT_ACCENT = "blue"
WIPE_PHRASE = "WIPE ME"
VERSION = "0.2.4"


class VaultError(ValueError):
    """A password, key or storage error suitable for display."""


def encode(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=True, separators=(",", ":")).encode("ascii")


def _b64(value):
    return urlsafe_b64encode(value).decode("ascii").rstrip("=")


def _unb64(value, length):
    data = b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    if len(data) != length or _b64(data) != value:
        raise ValueError
    return data


def _protected(kind, ident, binding=None):
    result = {"alg": "A256KW", "enc": "A256GCM", "typ": kind, "kid": ident}
    if binding is not None:
        result["slots"] = binding
    return encode(result)


def _key(value):
    return jwk.JWK(kty="oct", k=_b64(value))


def _seal(data, kek, protected):
    token = jwe.JWE(data, protected=protected, algs=list(ALGORITHMS))
    token.add_recipient(_key(kek))
    return token.serialize(compact=True)


def _open(token, kek, protected):
    if token.count(".") != 4 or len(token) > LIMIT or token.split(".", 1)[0] != _b64(protected):
        raise ValueError
    message = jwe.JWE(algs=list(ALGORITHMS))
    message.deserialize(token, key=_key(kek))
    return message.payload


def _password(value, salt, *, new=False):
    if not isinstance(value, str) or not value or len(value) > 1024:
        raise VaultError("Enter your vault password.")
    if new and len(value) < 12:
        raise VaultError("Use at least 12 characters for the vault password.")
    return Argon2id(salt=salt, length=32, iterations=3, lanes=4, memory_cost=65536).derive(value.encode("utf-8"))


def _new(password):
    salt, master = secrets.token_bytes(16), secrets.token_bytes(32)
    ident = _b64(secrets.token_bytes(16))
    header = {"id": ident, "format": FORMAT, "device": None, "salt": _b64(salt)}
    header["password"] = _seal(master, _password(password, salt, new=True), _protected("stillseal-password", ident))
    return header, bytearray(master)


def _payload_header(header):
    return _protected("stillseal-keys", header["id"], _b64(hashlib.sha256(encode(header)).digest()))


def _pack(header, state, master):
    result = encode({**header, "payload": _seal(encode(state), master, _payload_header(header))})
    if len(result) > LIMIT:
        raise VaultError("The vault reached its size limit.")
    return result


def _bounded_object(raw, limit):
    # Limit structural depth before the JSON decoder allocates objects.
    quoted = False
    depth = tokens = 0
    for mark in re.finditer(rb'\\.|"|[{}\[\],:]', raw):
        char = mark[0]
        if char == b'"':
            quoted = not quoted
        elif not quoted:
            tokens += 1
            depth += int(char in (b"{", b"[")) - int(char in (b"}", b"]"))
            if depth < 0 or depth > limit or tokens > 280000:
                raise ValueError
    if depth or quoted:
        raise ValueError
    return json.loads(raw.decode("utf-8"), object_pairs_hook=archive._unique)


def _name(value):
    if not isinstance(value, str) or not 1 <= len(value.strip()) <= 100 or any(
        unicodedata.category(c).startswith("C") for c in value
    ):
        raise VaultError("Enter a name of 1 to 100 characters.")
    return value.strip()


def _read(path):
    with archive.read_file(path) as stream:
        data = stream.read(LIMIT + 1)
    if len(data) > LIMIT:
        raise VaultError("The vault exceeds 16 MiB.")
    return data


def _state(raw, password):
    try:
        outer = _bounded_object(raw, 3)
        if set(outer) != {"format", "id", "salt", "password", "device", "payload"} or outer["format"] != FORMAT:
            raise ValueError
        _unb64(outer["id"], 16)
        token = outer.pop("payload")
        master = _open(outer["password"], _password(password, _unb64(outer["salt"], 16)),
                       _protected("stillseal-password", outer["id"]))
        if len(master) != 32:
            raise ValueError
        state = _bounded_object(_open(token, master, _payload_header(outer)), 4)
        extra = set(state) - {"identities", "contacts"}
        if extra - {"passwordManager", SETTINGS} or not {"identities", "contacts"} <= set(state):
            raise ValueError
        _settings_record(state)
        if "passwordManager" in state:
            passwords.validate(_password_records(state))
        if len(set(state["identities"]) | set(state["contacts"])) > 128:
            raise ValueError
        for group in ("identities", "contacts"):
            for key, row in state[group].items():
                own = group == "identities"
                expected = {"public", "name", "created"} | ({"private", "active"} if own else set())
                if not ID.fullmatch(key) or set(row) != expected:
                    raise ValueError
                public = row["public"].encode("ascii")
                if len(public) > 16384 or archive.fingerprint(public) != key or archive.validate_public(public) != public:
                    raise ValueError
                if own and (type(row["active"]) is not bool or len(row["private"]) > 16384
                            or archive.public_from_private(row["private"].encode("ascii")) != public):
                    raise ValueError
                _name(row["name"])
                datetime.fromisoformat(row["created"].replace("Z", "+00:00"))
        return outer, state, bytearray(master)
    except (KeyError, TypeError, AttributeError, ValueError, jwe.InvalidJWEData, jwe.InvalidJWEOperation) as error:
        raise VaultError("Incorrect password or invalid vault backup.") from error


def _password_records(state):
    raw = state.get("passwordManager")
    if raw is None:
        return passwords.empty()
    if not isinstance(raw, str) or len(raw.encode("utf-16-le")) > PASSWORD_LIMIT * 2:
        raise VaultError("The password collection exceeds its size limit.")
    # Android stores this record as a string inside the authenticated payload.
    return _bounded_object(raw.encode("utf-8"), 5)


def _settings_record(state):
    raw = state.get(SETTINGS)
    if raw is None:
        return None
    if not isinstance(raw, dict) or set(raw) != {"accent"}:
        raise ValueError
    accent = raw["accent"]
    if not isinstance(accent, str) or accent not in ACCENTS:
        raise ValueError
    return {"accent": accent}


def accent_of(state):
    record = state.get(SETTINGS) if isinstance(state, dict) else None
    if isinstance(record, dict) and record.get("accent") in ACCENTS:
        return record["accent"]
    return DEFAULT_ACCENT


@contextmanager
def _file_lock(path):
    flag = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    with os.fdopen(os.open(path, flag, 0o600), "r+b") as file:
        if os.name == "nt":
            import msvcrt
            if os.fstat(file.fileno()).st_size == 0:
                file.write(b"\0")
                file.flush()
            file.seek(0)
            msvcrt.locking(file.fileno(), msvcrt.LK_LOCK, 1)
            try:
                yield
            finally:
                file.seek(0)
                msvcrt.locking(file.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            fcntl.flock(file.fileno(), fcntl.LOCK_EX)
            yield


class Vault:
    def __init__(self, directory, idle=300):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        archive.safe_local(self.directory)
        if os.name != "nt":
            info = self.directory.stat()
            if info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise VaultError("The vault directory must belong to you with mode 0700.")
        self.path = self.directory / "vault.ssv"
        self.guard = self.directory / "vault.lock"
        self._mutex = threading.RLock()
        self._header = self._data = self._master = self._revision = None
        self._deadline = 0.0
        self._idle = idle

    def lock(self):
        with self._mutex:
            if self._master:
                self._master[:] = b"\0" * len(self._master)
            self._header = self._data = self._master = self._revision = None

    def _tick(self):
        if self._master is not None and time.monotonic() >= self._deadline:
            self.lock()

    def require(self):
        self._tick()
        if self._master is None:
            raise VaultError("Unlock your vault first.")
        self._deadline = time.monotonic() + self._idle

    def touch(self):
        with self._mutex:
            if self._master is not None:
                self.require()

    def _install(self, contents, header, data, master):
        self.lock()
        self._header, self._data, self._master = header, data, master
        self._revision = hashlib.sha256(contents).digest()
        self._deadline = time.monotonic() + self._idle

    def _fresh(self, password, data):
        header, master = _new(password)
        raw = _pack(header, data, master)
        with _file_lock(self.guard):
            if self.path.exists():
                raise VaultError("A vault already exists on this device.")
            archive.put_new(self.path, raw)
        self._install(raw, header, data, master)

    def create(self, password):
        with self._mutex:
            self._fresh(password, {"identities": {}, "contacts": {}})

    def unlock(self, password):
        with self._mutex:
            raw = _read(self.path)
            self._install(raw, *_state(raw, password))

    def status(self):
        with self._mutex:
            self._tick()
            locked = self._master is None
            def rows(group):
                if locked:
                    return []
                return [{k: row[k] for k in ("name", "created", "active") if k in row} |
                        {"id": ident, "fingerprint": ident}
                        for ident, row in self._data[group].items()]
            return {"exists": self.path.exists(), "locked": locked, "unlocked": not locked,
                    "identities": rows("identities"), "contacts": rows("contacts"), "idleMinutes": 5,
                    "accent": DEFAULT_ACCENT if locked else accent_of(self._data),
                    "hardware": {"available": False, "enrolled": False,
                                 "reason": "Device-bound unlock is available in the Android build."},
                    "version": VERSION,
                    "revision": None if locked or self._revision is None else self._revision.hex()}

    def _commit(self, data):
        encoded = _pack(self._header, data, self._master)
        with _file_lock(self.guard):
            if hashlib.sha256(_read(self.path)).digest() != self._revision:
                self.lock()
                raise VaultError("The vault changed in another session. Unlock it again.")
            fd, temp = tempfile.mkstemp(prefix=".vault-", dir=self.directory)
            try:
                with os.fdopen(fd, "wb") as stream:
                    stream.write(encoded)
                    stream.flush()
                    os.fsync(stream.fileno())
                os.replace(temp, self.path)
            finally:
                with suppress(FileNotFoundError):
                    os.unlink(temp)
        self._data = data
        self._revision = hashlib.sha256(encoded).digest()

    def _row(self, group, ident):
        try:
            return self._data[group][ident]
        except KeyError as error:
            raise VaultError("The selected key is unavailable.") from error

    def _insert(self, group, name, key, private=None, retire=None):
        name = _name(name)
        canonical = archive.validate_public(key)
        ident = archive.fingerprint(canonical)
        data = deepcopy(self._data)
        union = set(data["identities"]) | set(data["contacts"])
        if ident in union or len(union | {ident}) > 128:
            raise VaultError("This key is already saved or the vault holds 128 keys.")
        row = {"name": name, "created": datetime.now(timezone.utc).isoformat(), "public": canonical.decode("ascii")}
        if private is not None:
            row.update(private=private.decode("ascii"), active=True)
        if retire is not None:
            data[group][retire]["active"] = False
        data[group][ident] = row
        self._commit(data)
        return ident

    def add(self, group, name, raw=None):
        with self._mutex:
            self.require()
            if group == "contacts":
                return self._insert(group, name, raw)
            key, priv = archive.make_keys() if raw is None else (archive.public_from_private(raw), raw)
            return self._insert(group, name, key, priv)

    def rotate(self, ident):
        with self._mutex:
            self.require()
            old = self._row("identities", ident)
            if not old["active"]:
                raise VaultError("This key is already retired.")
            public, private = archive.make_keys()
            return self._insert("identities", old["name"], public, private, retire=ident)

    def contact(self, ident, name=None):
        with self._mutex:
            self.require()
            self._row("contacts", ident)
            data = deepcopy(self._data)
            if name is None:
                del data["contacts"][ident]
            else:
                data["contacts"][ident]["name"] = _name(name)
            self._commit(data)

    def public(self, ident, *, active=False):
        with self._mutex:
            self.require()
            row = self._data["identities"].get(ident) or self._row("contacts", ident)
            if active and row.get("active", True) is False:
                raise VaultError("Choose an active recipient key.")
            return row["public"].encode("ascii")

    def keys(self, chosen):
        with self._mutex:
            self.require()
            private = decryption_keys.select(self._data["identities"], chosen)
            public = [r["public"].encode("ascii") for r in {**self._data["contacts"], **self._data["identities"]}.values()]
            return private, public

    def signing(self, ident):
        with self._mutex:
            self.require()
            row = self._row("identities", ident)
            if not row["active"]:
                raise VaultError("Choose an active signing identity.")
            return row["private"].encode("ascii")

    def backup(self, out, password, ident=None):
        with self._mutex:
            self.require()
            if ident is None:
                data = self._data
            else:
                data = {"contacts": {}, "identities": {ident: self._row("identities", ident)}}
                if SETTINGS in self._data:
                    data[SETTINGS] = deepcopy(self._data[SETTINGS])
            if password:
                header, master = _new(password)
            else:
                header, master = {**self._header, "device": None}, self._master
            archive.put_new(out, _pack(header, data, master))

    def restore(self, source, password, *, merge=False):
        with self._mutex:
            _, data, master = _state(_read(source), password)
            master[:] = b"\0" * len(master)
            if not merge:
                self._fresh(password, data)
                return True
            self.require()
            if len(data["identities"]) != 1 or data["contacts"] or data.get("passwordManager"):
                raise VaultError("Choose a backup containing a single identity.")
            ident, row = next(iter(data["identities"].items()))
            if ident in self._data["identities"] or ident in self._data["contacts"]:
                raise VaultError("This key is already saved.")
            merged = deepcopy(self._data)
            merged["identities"][ident] = row
            if SETTINGS in data:
                merged[SETTINGS] = deepcopy(data[SETTINGS])
            if len(set(merged["identities"]) | set(merged["contacts"])) > 128:
                raise VaultError("The vault holds 128 keys.")
            self._commit(merged)
            return ident

    def set_accent(self, accent):
        if not isinstance(accent, str) or accent not in ACCENTS:
            raise VaultError("Choose a supported accent color.")
        with self._mutex:
            self.require()
            data = deepcopy(self._data)
            data[SETTINGS] = {"accent": accent}
            self._commit(data)

    def wipe(self, confirm, revision=None):
        if confirm != WIPE_PHRASE:
            raise VaultError("Type WIPE ME to wipe this vault.")
        with self._mutex:
            self.require()
            expected = self._revision
            if expected is None:
                raise VaultError("Unlock your vault first.")
            if revision is not None:
                try:
                    confirmed = bytes.fromhex(revision) if isinstance(revision, str) else bytes(revision)
                except (TypeError, ValueError) as error:
                    self.lock()
                    raise VaultError("The vault changed in another session. Unlock it again.") from error
                if confirmed != expected:
                    self.lock()
                    raise VaultError("The vault changed in another session. Unlock it again.")
            with _file_lock(self.guard):
                if self.path.exists():
                    current = hashlib.sha256(_read(self.path)).digest()
                    if current != expected:
                        self.lock()
                        raise VaultError("The vault changed in another session. Unlock it again.")
                    self.path.unlink()
            self.lock()

    def password(self, op, data):
        with self._mutex:
            self.require()
            manager = _password_records(self._data)
            if op in passwords.READ_OPERATIONS:
                return passwords.read(manager, op, data)
            result = passwords.edit(manager, op, data)
            state = deepcopy(self._data)
            raw = json.dumps(manager, ensure_ascii=False, separators=(",", ":"))
            if len(raw.encode("utf-16-le")) > PASSWORD_LIMIT * 2:
                raise VaultError("The password collection reached its size limit.")
            if manager["entries"] or manager["categories"]:
                state["passwordManager"] = raw
            else:
                state.pop("passwordManager", None)
            self._commit(state)
            return result
