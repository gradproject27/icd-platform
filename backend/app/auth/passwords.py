"""Password hashing and policy (docs/auth-and-threat-model.md A2.9, A2.10)."""

import secrets
import threading

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

MIN_LENGTH, MAX_LENGTH = 12, 128
# Argon2id with the library defaults: RFC 9106, second recommended option (64 MiB per hash).
_hasher = PasswordHasher()
# At most this many hashes at once, so a burst of logins cannot use up the memory.
_slots = threading.BoundedSemaphore(4)
_COMMON = (
    "password", "123456", "qwerty", "letmein", "welcome", "administrator", "changeme",
    "iloveyou", "abc123", "111111", "000000",
)  # fmt: skip


class WeakPassword(ValueError):
    pass


def check_policy(password: str, username: str) -> None:
    if not MIN_LENGTH <= len(password) <= MAX_LENGTH:
        raise WeakPassword(f"The password must have {MIN_LENGTH} to {MAX_LENGTH} characters.")
    rest = password.lower()
    for word in (username.lower(), *_COMMON):
        rest = rest.replace(word, "")
    if len(set(rest)) < 5:
        raise WeakPassword("The password is too easy to guess.")


def hash_password(password: str) -> str:
    with _slots:
        return _hasher.hash(password)


# For a name that does not exist, so that answer takes as long as a wrong password.
_NOBODY = _hasher.hash(secrets.token_urlsafe(16))


def verify_password(password_hash: str | None, password: str) -> bool:
    with _slots:
        try:
            _hasher.verify(password_hash or _NOBODY, password)
        except (VerificationError, InvalidHashError):
            return False
    return password_hash is not None


def needs_rehash(password_hash: str) -> bool:
    return _hasher.check_needs_rehash(password_hash)


def generate_password() -> str:
    return secrets.token_urlsafe(15)
