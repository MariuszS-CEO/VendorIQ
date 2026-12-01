"""Authentication primitives and the role-based access control (RBAC) matrix.

bcrypt password hashes plus opaque, revocable bearer tokens (only a SHA-256 digest is stored).
"""

import hashlib
import secrets
from enum import StrEnum

import bcrypt

from vendoriq.api.config import get_settings

TOKEN_PREFIX = "viq_"  # noqa: S105 - public prefix so leaked tokens are easy for secret scanners to detect


class Permission(StrEnum):
    VIEW = "portfolio:view"  # register, vendor detail, heat map, country, privacy, contracts
    EDIT_VENDORS = "vendors:edit"  # create / update vendor profiles and re-assess
    REVIEW_CONTRACTS = "contracts:review"  # record contract review decisions
    EXPORT = "reports:export"  # executive report (PDF / Excel) and GRC export
    VIEW_AUDIT = "audit:view"


ROLE_PERMISSIONS: dict[str, frozenset[Permission]] = {
    "admin": frozenset(Permission),
    "risk_manager": frozenset(Permission),
    "analyst": frozenset({Permission.VIEW, Permission.EDIT_VENDORS, Permission.EXPORT}),
    # Executives read the portfolio and reports; they cannot change assessments.
    "executive": frozenset({Permission.VIEW, Permission.EXPORT}),
}
ROLES = tuple(ROLE_PERMISSIONS)


def has_permission(role: str, permission: Permission) -> bool:
    return permission in ROLE_PERMISSIONS.get(role, frozenset())


def hash_password(password: str) -> str:
    rounds = get_settings().bcrypt_rounds
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=rounds)).decode("ascii")


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), password_hash.encode("ascii"))
    except ValueError:
        return False


_DUMMY_HASH: dict[int, str] = {}


def burn_password_check(password: str) -> None:
    """Spend the same bcrypt work as a real check so unknown accounts are not distinguishable by timing."""
    rounds = get_settings().bcrypt_rounds
    if rounds not in _DUMMY_HASH:
        _DUMMY_HASH[rounds] = bcrypt.hashpw(b"timing-equalizer", bcrypt.gensalt(rounds=rounds)).decode("ascii")
    verify_password(password, _DUMMY_HASH[rounds])


def new_token() -> tuple[str, str]:
    """Return ``(token, sha256_hex)``. Only the digest is persisted."""
    token = TOKEN_PREFIX + secrets.token_urlsafe(32)
    return token, digest_token(token)


def digest_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()
