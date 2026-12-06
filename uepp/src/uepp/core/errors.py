class UEPPError(Exception):
    code = "error"
    status = 500


class NotFound(UEPPError):
    code, status = "not_found", 404


class Conflict(UEPPError):
    code, status = "conflict", 409


class InvalidInput(UEPPError):
    code, status = "invalid_input", 422


class AuthError(UEPPError):
    code, status = "unauthorized", 401


class Forbidden(UEPPError):
    code, status = "forbidden", 403


class ConfigError(UEPPError):
    code, status = "configuration_error", 500


class ServiceUnavailable(UEPPError):
    code, status = "service_unavailable", 503
