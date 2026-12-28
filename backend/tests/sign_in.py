"""Signs in as Supabase Auth does, with a key of the tests' own."""

import time
from typing import Any

import jwt
from cryptography.hazmat.primitives.asymmetric import ec
from jwt.algorithms import ECAlgorithm

PROJECT = "https://project.supabase.test"
DANA = "dana.whitfield@undercover.example"
MARCUS = "marcus.oyelaran@undercover.example"
KEY_ID = "test-key"
KEY = ec.generate_private_key(ec.SECP256R1())


def public_keys() -> dict[str, Any]:
    """What the project's /auth/v1/.well-known/jwks.json returns."""
    key = ECAlgorithm.to_jwk(KEY.public_key(), as_dict=True)
    return {"keys": [key | {"kid": KEY_ID, "alg": "ES256", "use": "sig"}]}


def token(email: str, key: Any = KEY, algorithm: str = "ES256", **changed: Any) -> str:
    """An access token, with any of its claims changed, or left out if it's None
    or an empty email."""
    issued = int(time.time())
    claims = {
        "iss": f"{PROJECT}/auth/v1",
        "aud": "authenticated",
        "iat": issued,
        "exp": issued + 3600,
        "email": email or None,
        **changed,
    }
    kept = {name: value for name, value in claims.items() if value is not None}
    return jwt.encode(kept, key, algorithm, headers={"kid": KEY_ID})


def headers(email: str, **changed: Any) -> dict[str, str]:
    """The header that signs a request in as a handler."""
    return {"Authorization": f"Bearer {token(email, **changed)}"}
