import os
import time

import jwt
import pytest

from uepp.config.settings import Settings
from uepp.core import auth, tracing
from uepp.core.errors import AuthError, ServiceUnavailable

SECRET = "test-secret-that-is-long-enough-32b"


def settings(**kw):
    return Settings(_env_file=None, **{"supabase_jwt_secret": SECRET, "supabase_jwks_url": None,
                                       "supabase_url": None, "supabase_jwt_issuer": None, **kw})


def token(**claims):
    body = {"sub": "u", "aud": "authenticated", "exp": int(time.time()) + 60,
            "app_metadata": {"tenant_id": "t"}, **claims}
    return jwt.encode(body, SECRET, algorithm="HS256")


def test_masking_cannot_be_switched_off_by_an_existing_variable(monkeypatch):
    for name in ("LANGSMITH_HIDE_INPUTS", "LANGSMITH_HIDE_OUTPUTS"):
        monkeypatch.setenv(name, "false")
    tracing.configure_tracing()
    assert os.environ["LANGSMITH_HIDE_INPUTS"] == os.environ["LANGSMITH_HIDE_OUTPUTS"] == "true"


def test_issuer_is_checked():
    config = settings(supabase_url="https://project.example.co/")
    good = token(iss="https://project.example.co/auth/v1")
    assert auth.verify_token(good, config).tenant_id == "t"
    for bad in (token(), token(iss="https://other.example.co/auth/v1")):
        with pytest.raises(AuthError):
            auth.verify_token(bad, config)


def test_key_service_outage_is_not_reported_as_a_bad_login(monkeypatch):
    class Down:
        def get_signing_key_from_jwt(self, _):
            raise jwt.PyJWKClientConnectionError("unreachable")

    monkeypatch.setattr(auth, "_jwks_client", lambda url: Down())
    with pytest.raises(ServiceUnavailable):
        auth.verify_token(token(), settings(supabase_jwks_url="https://keys.example.co"))
