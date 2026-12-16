import logging

from django.db import OperationalError
from rest_framework.response import Response
from rest_framework.views import exception_handler
from rest_framework.exceptions import AuthenticationFailed

from api.party_identity import DependencyUnavailable

from api.auth import AuthenticationUnavailableError

logger = logging.getLogger("api")


def api_exception_handler(exc, context):
    """Return retryable responses for auth or Discovery database outages."""
    if isinstance(exc, AuthenticationFailed):
        return Response(
            {"detail": str(exc.detail)},
            status=401,
            headers={"WWW-Authenticate": "Bearer"},
        )

    if isinstance(exc, DependencyUnavailable):
        return Response(
            {"detail": str(exc.detail)}, status=503, headers={"Retry-After": "5"}
        )

    if isinstance(exc, AuthenticationUnavailableError):
        logger.exception("Supabase signing keys unavailable")
        return Response(
            {
                "detail": "Authentication is temporarily unavailable.",
                "code": "authentication_unavailable",
            },
            status=503,
            headers={"Retry-After": "5"},
        )

    if isinstance(exc, OperationalError):
        request = context.get("request")
        path = request.path if request is not None else "unknown"
        logger.exception("Discovery database unavailable while handling %s", path)
        return Response(
            {
                "detail": "Discovery database is temporarily unavailable.",
                "code": "database_unavailable",
            },
            status=503,
            headers={"Retry-After": "5"},
        )

    return exception_handler(exc, context)
