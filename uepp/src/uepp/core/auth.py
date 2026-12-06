"""Supabase JWT check and tenant resolution."""
from functools import lru_cache

import jwt

from uepp.config.settings import Settings
from uepp.core.errors import AuthError, ConfigError, ServiceUnavailable
from uepp.core.logging import get_logger
from uepp.core.tenant import PUBLIC_TENANT, Principal


log = get_logger(__name__)


@lru_cache
def _jwks_client(url: str) -> jwt.PyJWKClient:
    return jwt.PyJWKClient(url)


def verify_token(token: str, settings: Settings) -> Principal:
    try:
        if settings.supabase_jwks_url:
            key = _jwks_client(settings.supabase_jwks_url).get_signing_key_from_jwt(token).key
            algorithms = ["ES256", "RS256"]
        elif settings.supabase_jwt_secret:
            key, algorithms = settings.supabase_jwt_secret, ["HS256"]
        else:
            raise ConfigError("Set UEPP_SUPABASE_JWKS_URL or UEPP_SUPABASE_JWT_SECRET")
        issuer = settings.supabase_jwt_issuer or (
            f"{settings.supabase_url.rstrip('/')}/auth/v1" if settings.supabase_url else None)
        claims = jwt.decode(
            token, key, algorithms=algorithms, audience=settings.jwt_audience, issuer=issuer,
            options={"require": ["exp", "sub", *(["iss"] if issuer else [])]},
        )
    except jwt.PyJWKClientConnectionError as exc:
        log.error("signing keys could not be fetched: %s", exc)
        raise ServiceUnavailable("The authentication service is unavailable") from exc
    except jwt.PyJWTError as exc:
        raise AuthError("Invalid or expired token") from exc
    # app_metadata is server-controlled; user_metadata is user-editable and never trusted.
    meta = claims.get("app_metadata") or {}
    tenant = meta.get("tenant_id")
    if not tenant:
        raise AuthError("Token carries no tenant")
    if str(tenant) == PUBLIC_TENANT:
        raise AuthError("The public tenant is reserved")  # publishing uses a role, not this tenant
    return Principal(str(tenant), str(claims["sub"]), meta.get("role"))
