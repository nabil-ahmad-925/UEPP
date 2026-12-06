from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from uepp.config.settings import Settings
from uepp.core.auth import verify_token
from uepp.core.db import Database
from uepp.core.errors import AuthError
from uepp.core.tenant import Principal, Scope
from uepp.ingestion.context import Services

_bearer = HTTPBearer(auto_error=False)


def get_services(request: Request) -> Services:
    return request.app.state.services


def get_settings(services: Services = Depends(get_services)) -> Settings:
    return services.settings


def get_db(services: Services = Depends(get_services)) -> Database:
    return services.db


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    settings: Settings = Depends(get_settings),
) -> Principal:
    if settings.auth_disabled:
        return Principal(settings.dev_tenant, "local-user", None)
    if credentials is None:
        raise AuthError("Missing bearer token")
    return verify_token(credentials.credentials, settings)


def get_tenant(user: Principal = Depends(get_current_user)) -> Scope:
    return Scope.for_user(user)
