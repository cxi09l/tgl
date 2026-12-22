"""The Toggl account that a database belongs to."""

import hashlib
import hmac
import os
from dataclasses import dataclass

from requests.auth import HTTPBasicAuth


@dataclass(frozen=True)
class CredentialsHash:
    """Recognises credentials that were used before, without containing them."""

    salt: bytes
    digest: bytes

    @classmethod
    def of(cls, auth: HTTPBasicAuth) -> "CredentialsHash":
        salt = os.urandom(16)
        return cls(salt, _digest(auth, salt))

    def matches(self, auth: HTTPBasicAuth) -> bool:
        return hmac.compare_digest(self.digest, _digest(auth, self.salt))


@dataclass(frozen=True)
class Account:
    id: int
    credentials: CredentialsHash


def _digest(auth: HTTPBasicAuth, salt: bytes) -> bytes:
    # The credentials can be a password, so guessing them from the hash has to be slow.
    return hashlib.scrypt(f"{auth.username}:{auth.password}".encode(), salt=salt, n=2**14, r=8, p=1)
