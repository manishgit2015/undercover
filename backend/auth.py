"""Who is signed in: the handler behind the token that Supabase Auth gave the
dashboard, which it sends with each action."""

import logging
import os
from functools import cache
from http import HTTPStatus
from typing import Annotated, Any

import jwt
from fastapi import APIRouter, Depends, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select

from backend import common
from backend.database import engine, handlers
from backend.models import Handler

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api")

# The project signs with a key pair, so a token signed with a shared secret is never
# one of its own.
ALGORITHMS = ["ES256", "RS256"]
AUDIENCE = "authenticated"
KEYS_TIMEOUT = 5
# How far the computer's clock may be from Supabase's, in seconds.
CLOCK_LEEWAY = 30
SIGN_IN = "Sign in to do this."
NOT_SET_UP = "Sign-in isn't set up: VITE_SUPABASE_URL is missing."
NO_KEYS = "Your sign-in can't be checked just now. Try again in a minute."
NOT_A_HANDLER = "This sign-in doesn't belong to one of our claims handlers."
NOT_SENIOR = (
    "can't do this. Only a handler who can sign off payouts over the approval limit "
    "can."
)

bearer = HTTPBearer(auto_error=False, description="Supabase Auth's access token")
Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]


@cache
def public_keys(issuer: str) -> jwt.PyJWKClient:
    """The project's public keys, fetched when they're needed and kept a while."""
    url = f"{issuer}/.well-known/jwks.json"
    return jwt.PyJWKClient(url, timeout=KEYS_TIMEOUT)


def no_keys(error: Exception) -> HTTPException:
    """What to raise when the public keys can't be fetched, or can't be read."""
    logger.warning("Supabase's public keys can't be fetched: %s", error)
    return HTTPException(HTTPStatus.SERVICE_UNAVAILABLE, NO_KEYS)


def read_token(token: str) -> dict[str, Any]:
    """Check a token's signature, issuer, audience and dates, and return its claims."""
    project = os.getenv("VITE_SUPABASE_URL")
    if not project:
        raise HTTPException(HTTPStatus.SERVICE_UNAVAILABLE, NOT_SET_UP)
    issuer = f"{project.rstrip('/')}/auth/v1"
    # PyJWT lets some faults through as they are: a connection that's reset is an
    # OSError, and an answer that isn't JSON a ValueError.
    try:
        keys = public_keys(issuer)
        keys.get_signing_keys()
    except (jwt.PyJWTError, OSError, ValueError) as error:
        raise no_keys(error) from error
    try:
        return jwt.decode(
            token,
            keys.get_signing_key_from_jwt(token),
            algorithms=ALGORITHMS,
            audience=AUDIENCE,
            issuer=issuer,
            leeway=CLOCK_LEEWAY,
            options={"require": ["exp", "iss", "aud", "email"]},
        )
    except (jwt.PyJWKClientConnectionError, OSError, ValueError) as error:
        raise no_keys(error) from error
    except jwt.PyJWTError as error:
        raise HTTPException(HTTPStatus.UNAUTHORIZED, SIGN_IN) from error


def find_handler(email: str) -> Handler:
    """The handler with an email address, or a 403."""
    query = select(handlers).where(func.lower(handlers.c.email) == email.lower())
    with engine().connect() as db:
        row = db.execute(query).mappings().one_or_none()
    if row is None:
        raise HTTPException(HTTPStatus.FORBIDDEN, NOT_A_HANDLER)
    return Handler(**row)


async def signed_in(credentials: Credentials) -> Handler:
    """The handler who sent the request. An operation takes this before its own
    database connection, so the lookup has given its turn back by then."""
    if credentials is None:
        raise HTTPException(HTTPStatus.UNAUTHORIZED, SIGN_IN)
    claims = await run_in_threadpool(read_token, credentials.credentials)
    async with common.turns:
        return await run_in_threadpool(find_handler, claims["email"])


SignedIn = Annotated[Handler, Depends(signed_in)]


def senior(handler: SignedIn) -> Handler:
    """The signed-in handler, if they can sign off over the limit, or a 403."""
    if not handler.can_approve_over_limit:
        raise HTTPException(HTTPStatus.FORBIDDEN, f"{handler.name} {NOT_SENIOR}")
    return handler


# The handlers who may change the agent or a setting.
SeniorHandler = Annotated[Handler, Depends(senior)]


@router.get("/signed-in-handler", operation_id="get_signed_in_handler")
def get_signed_in_handler(handler: SignedIn) -> Handler:
    """Get the signed-in handler, and whether they can sign off over the limit."""
    return handler
