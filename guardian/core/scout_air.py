"""Independent, opt-in account composition for Scout on Air."""

import hashlib
import os
import re
import time
from dataclasses import dataclass, field
from functools import lru_cache
from urllib.parse import urlsplit
from uuid import UUID

import jwt
from fastapi import HTTPException, Request
from sqlalchemy import select
from starlette.concurrency import run_in_threadpool

from guardian.core.auth import (
    ACCOUNT_SESSION_PURPOSE,
    _verified_session_token_claims,
    issue_session_token,
    resolve_account_session_subject,
)
from guardian.core.auth_dependencies import extract_session_token
from guardian.core.db import load_guardian_db_from_env
from guardian.core.preview_access import is_private_preview, preview_approved_emails
from guardian.core.session_store import DEFAULT_SESSION_TTL_SECONDS, SessionStore
from guardian.core.supported_profile import get_requested_supported_profile_name
from guardian.db.models import AccountActivationCapability, User
from guardian.queue.redis_queue import run_with_redis_timeout

AIR_HOST = "air.codexify.space"
AIR_ORIGIN = "https://" + AIR_HOST
AIR_SERVING_PROFILE = "v1-air-cloud-web"
ACCOUNT_HEADER = "X-Guardian-Account-Session"
SAFE_HEADERS = {"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"}
ACCOUNT_INVALID = {"X-Guardian-Auth-Failure": "ACCOUNT_SESSION_INVALID"}
PREVIEW_CLIENT_ID = "53bc5fc5-aba1-4b4e-8541-30772ce12c20"


def _account_eligibility_policy() -> str | None:
    policy = os.getenv("CODEXIFY_SCOUT_AIR_ACCOUNT_ELIGIBILITY", "invitation-only")
    return (
        policy if policy in {"invitation-only", "approved-existing-account"} else None
    )


@dataclass(frozen=True)
class AirConfiguration:
    issuer: str
    audience: str
    client_id: str
    authorization_shape: str
    signing_key: bytes = field(repr=False)


def configuration(preview_audience: str) -> AirConfiguration | None:
    if (
        os.getenv("CODEXIFY_SCOUT_AIR_ACCOUNTS_ENABLED") != "1"
        or get_requested_supported_profile_name() != AIR_SERVING_PROFILE
        or not is_private_preview()
        or os.getenv("GUARDIAN_AUTH_MODE") != "remote"
        or os.getenv("CODEXIFY_MULTI_USER_ENABLED") != "true"
        or _account_eligibility_policy() is None
    ):
        return None
    issuer = os.getenv("CODEXIFY_SCOUT_AIR_ACCESS_ISSUER", "")
    audience = os.getenv("CODEXIFY_SCOUT_AIR_ACCESS_AUDIENCE", "")
    client_id = os.getenv("CODEXIFY_SCOUT_AIR_ACCESS_CLIENT_ID", "")
    shape = os.getenv("CODEXIFY_SCOUT_AIR_AUTHORIZATION_SHAPE", "")
    secret = os.getenv("CODEXIFY_SCOUT_AIR_SESSION_SECRET", "")
    try:
        url = urlsplit(issuer)
        if not (
            url.scheme == "https"
            and url.hostname
            and re.fullmatch(r"[a-z0-9-]+(?:\.[a-z0-9-]+)+", url.hostname)
            and issuer == "https://" + url.hostname
            and str(UUID(client_id)) == client_id
            and client_id != PREVIEW_CLIENT_ID
        ):
            return None
    except ValueError:
        return None
    if (
        not re.fullmatch(r"[0-9a-f]{64}", audience)
        or audience == preview_audience
        or shape not in {"edge-consumed", "opaque-forwarded"}
        or not re.fullmatch(r"[0-9a-f]{64}", secret)
        or not os.getenv("GUARDIAN_SESSION_SECRET")
        or secret
        in {
            os.getenv("GUARDIAN_SESSION_SECRET"),
            os.getenv("GUARDIAN_JWT_SECRET"),
            os.getenv("GUARDIAN_API_KEY"),
        }
    ):
        return None
    return AirConfiguration(issuer, audience, client_id, shape, secret.encode("ascii"))


def matches_origin(request: Request) -> bool:
    # The Tunnel can forward to a local HTTP origin. The public origin is fixed,
    # and the signed, audience-bound assertion is still required.
    return request.headers.getlist("Host") in ([AIR_HOST], [AIR_HOST + ":443"])


def account_route(method: str, path: str) -> bool:
    if method == "POST":
        return path == "/api/auth/logout"
    return method == "GET" and (
        path in {"/api/projects", "/api/chat/threads"}
        or re.fullmatch(r"/api/chat/[1-9][0-9]*/messages", path) is not None
    )


@dataclass(frozen=True)
class AirNativePrincipal:
    account_id: str
    session_key: str = field(repr=False)


def _request_principal(
    request: Request | None, method: str
) -> AirNativePrincipal | None:
    if request is None:
        return None
    principal = getattr(request.state, "scout_air_principal", None)
    if not isinstance(principal, AirNativePrincipal):
        return None
    if request.scope.get("method") != method or not matches_origin(request):
        return None
    return principal if account_route(method, request.url.path) else None


def read_principal(request: Request | None) -> AirNativePrincipal | None:
    return _request_principal(request, "GET")


def logout_principal(request: Request | None) -> AirNativePrincipal | None:
    return _request_principal(request, "POST")


@lru_cache(maxsize=4)
def access_keys(issuer: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(issuer + "/cdn-cgi/access/certs", timeout=5)


def verify_assertion(assertion: str, config: AirConfiguration) -> None:
    key = access_keys(config.issuer).get_signing_key_from_jwt(assertion).key
    claims = jwt.decode(
        assertion,
        key,
        algorithms=["RS256"],
        audience=config.audience,
        issuer=config.issuer,
        options={"require": ["exp", "iat", "iss", "aud"]},
    )
    if claims["aud"] not in (config.audience, [config.audience]):
        raise jwt.InvalidAudienceError("Unexpected Air audience")


async def require_access(request: Request, config: AirConfiguration) -> None:
    assertions = request.headers.getlist("Cf-Access-Jwt-Assertion")
    if not matches_origin(request) or len(assertions) != 1 or not assertions[0]:
        raise HTTPException(401, "Air admission required", headers=SAFE_HEADERS)
    try:
        await run_in_threadpool(verify_assertion, assertions[0], config)
    except Exception:
        raise HTTPException(
            401, "Air admission required", headers=SAFE_HEADERS
        ) from None


def account_cookies(request: Request, name: str) -> list[str]:
    return [
        part.partition("=")[2].strip()
        for line in request.headers.getlist("Cookie")
        for part in line.split(";")
        if part.partition("=")[0].strip() == name
    ]


def foreign_selectors(request: Request) -> bool:
    return any(
        name in request.headers
        for name in ("X-API-Key", "X-Guardian-Key", "X-User-Id", "X-Admin-Token")
    ) or bool(account_cookies(request, "codexify_hosted_room_session"))


def require_native_shape(
    request: Request, config: AirConfiguration, *, with_account: bool
) -> None:
    values = request.headers.getlist("Authorization")
    shape_matches = (
        not values
        if config.authorization_shape == "edge-consumed"
        else len(values) == 1
        and re.fullmatch(r"Bearer oauth:[!-~]+", values[0]) is not None
        and "," not in values[0]
    )
    if (
        not shape_matches
        or len(request.headers.getlist(ACCOUNT_HEADER)) != int(with_account)
        or foreign_selectors(request)
        or account_cookies(request, "gc_session")
    ):
        raise HTTPException(400, "Air account transport rejected", headers=SAFE_HEADERS)


def require_eligible_account(subject: str) -> str:
    policy = _account_eligibility_policy()
    if policy is None or subject not in preview_approved_emails():
        raise HTTPException(401, "Air account session required", headers=SAFE_HEADERS)
    db = load_guardian_db_from_env()
    if db is None:
        raise HTTPException(503, "Air account store unavailable", headers=SAFE_HEADERS)
    account = select(User.id).where(User.id == subject)
    if policy == "invitation-only":
        account = (
            account.join(
                AccountActivationCapability,
                AccountActivationCapability.resulting_user_id == User.id,
            )
            .where(
                AccountActivationCapability.consumed_at.is_not(None),
                AccountActivationCapability.revoked_at.is_(None),
            )
            .limit(1)
        )
    with db.get_session() as session:
        eligible = session.scalar(account)
    if eligible != subject:
        raise HTTPException(401, "Air account session required", headers=SAFE_HEADERS)
    return subject


def browser_account(token: str) -> str:
    subject = resolve_account_session_subject(token, require_stored_session=True)
    return require_eligible_account(subject)


def browser_confirmation_token(request: Request) -> str:
    authorization = request.headers.getlist("Authorization")
    cookies = account_cookies(request, "gc_session")
    if (
        request.headers.getlist("Origin") != [AIR_ORIGIN]
        or len(authorization) + len(cookies) != 1
        or ACCOUNT_HEADER in request.headers
        or foreign_selectors(request)
    ):
        raise HTTPException(
            400, "Same-origin Air account confirmation required", headers=SAFE_HEADERS
        )
    token = extract_session_token(
        authorization[0] if authorization else None, cookies[0] if cookies else None
    )
    if not token:
        raise HTTPException(401, "Air account session required", headers=SAFE_HEADERS)
    return token


def air_session_key(token: str) -> str:
    return "scout:air:session:" + hashlib.sha256(token.encode("utf-8")).hexdigest()


class AirSessionStore(SessionStore):
    def _key(self, token: str) -> str:
        return air_session_key(token)

    def revoke_principal(self, principal: AirNativePrincipal) -> None:
        run_with_redis_timeout(lambda: self._client().delete(principal.session_key))


def issue_account(config: AirConfiguration, subject: str) -> tuple[str, int]:
    token, expiry = issue_session_token(
        subject=subject,
        ttl_seconds=DEFAULT_SESSION_TTL_SECONDS,
        purpose=ACCOUNT_SESSION_PURPOSE,
        signing_key=config.signing_key,
    )
    AirSessionStore().store(token, subject, DEFAULT_SESSION_TTL_SECONDS)
    return token, expiry


def native_account(token: str, config: AirConfiguration) -> str:
    claims = _verified_session_token_claims(token, signing_key=config.signing_key)
    if (
        claims
        and claims["purpose"] == ACCOUNT_SESSION_PURPOSE
        and int(claims["exp"]) > time.time()
    ):
        subject = claims["subject"]
        if isinstance(subject, str) and AirSessionStore().verify(token) == subject:
            try:
                return require_eligible_account(subject)
            except HTTPException as exc:
                if exc.status_code != 401:
                    raise
    raise HTTPException(
        401, "Air account session required", headers={**SAFE_HEADERS, **ACCOUNT_INVALID}
    )
