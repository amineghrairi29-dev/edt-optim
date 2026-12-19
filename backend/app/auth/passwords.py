"""Password hashing (Argon2id) and the password policy.

The policy follows NIST SP 800-63B: a minimum length, no composition rules. The maximum
length bounds the hashing work an attacker can ask for.
"""

from functools import lru_cache

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.config import get_settings

MIN_LENGTH = 10
MAX_LENGTH = 128


@lru_cache
def hasher() -> PasswordHasher:
    settings = get_settings()
    return PasswordHasher(
        time_cost=settings.argon2_time_cost,
        memory_cost=settings.argon2_memory_kib,
        parallelism=settings.argon2_parallelism,
    )


@lru_cache
def _dummy_hash() -> str:
    return hasher().hash("not a password of anyone")


def hash_password(password: str) -> str:
    return hasher().hash(password)


def verify_password(password_hash: str | None, password: str) -> bool:
    """True if ``password`` matches. Without a hash (unknown email), a dummy hash is checked
    anyway, so the answer takes the same time whether the account exists or not."""
    try:
        return hasher().verify(password_hash or _dummy_hash(), password) and bool(password_hash)
    except VerificationError, InvalidHashError:
        return False


def needs_rehash(password_hash: str) -> bool:
    """The hash was made with other parameters (they were raised since): rehash at login."""
    return hasher().check_needs_rehash(password_hash)


def password_problem(password: str, email: str) -> str | None:
    """Why the password is refused (an error code), or None."""
    if len(password) < MIN_LENGTH:
        return "password_too_short"
    if len(password) > MAX_LENGTH:
        return "password_too_long"
    if password.strip().lower() == email.strip().lower():
        return "password_is_email"
    return None
