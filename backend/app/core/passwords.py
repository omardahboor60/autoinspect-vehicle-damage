"""Password hashing (Argon2id) and the password policy.

Policy (mirrored in ``frontend/src/features/auth/schemas.ts``; the server is authoritative):

* 10 to 128 characters (``PASSWORD_MIN_LENGTH`` / ``PASSWORD_MAX_LENGTH``);
* at least one letter and at least one digit or symbol;
* not a single repeated character, and not the account's email address or its local part;
* not one of a short list of very common passwords.

Hashes use Argon2id with the ``argon2-cffi`` defaults (RFC 9106 low-memory profile:
time_cost=3, memory_cost=64 MiB, parallelism=4). Hashes created with older parameters are
upgraded transparently on the next successful sign-in.
"""

from __future__ import annotations

import re

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError

from app.core.errors import WeakPasswordError

PASSWORD_MIN_LENGTH = 10
PASSWORD_MAX_LENGTH = 128

_COMMON_PASSWORDS = frozenset(
    {
        "password123",
        "password1234",
        "passw0rd123",
        "1234567890",
        "12345678910",
        "qwertyuiop",
        "qwerty12345",
        "iloveyou123",
        "letmein1234",
        "welcome123",
        "admin12345",
        "abc1234567",
        "football123",
        "autoinspect1",
        "autoinspect123",
    }
)

_hasher = PasswordHasher()  # Argon2id is the library default type

# A valid hash of a random value, verified for unknown emails so that a sign-in attempt
# takes the same time whether or not the account exists.
_DUMMY_HASH = _hasher.hash("dummy-password-for-constant-time-checks")


def validate_password(password: str, *, email: str | None = None) -> None:
    """Raise ``WeakPasswordError`` with a user-facing reason if the policy is not met."""
    if len(password) < PASSWORD_MIN_LENGTH:
        raise WeakPasswordError(f"Use at least {PASSWORD_MIN_LENGTH} characters.")
    if len(password) > PASSWORD_MAX_LENGTH:
        raise WeakPasswordError(f"Use at most {PASSWORD_MAX_LENGTH} characters.")
    if not re.search(r"[^\W\d_]", password):
        raise WeakPasswordError("Include at least one letter.")
    if not re.search(r"[\d\W_]", password):
        raise WeakPasswordError("Include at least one number or symbol.")
    if len(set(password)) == 1:
        raise WeakPasswordError("Do not repeat a single character.")
    lowered = password.lower()
    if lowered in _COMMON_PASSWORDS:
        raise WeakPasswordError("This password is too common. Choose another one.")
    if email:
        local = email.split("@", 1)[0].lower()
        if lowered == email.lower() or (len(local) >= 4 and local in lowered):
            raise WeakPasswordError("Do not use your email address in the password.")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """Constant-effort verification. ``None`` (unknown account) checks a dummy hash."""
    try:
        return _hasher.verify(password_hash or _DUMMY_HASH, password) and password_hash is not None
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False


def needs_rehash(password_hash: str) -> bool:
    try:
        return _hasher.check_needs_rehash(password_hash)
    except InvalidHashError:
        return False
