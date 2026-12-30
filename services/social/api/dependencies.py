from django.conf import settings
from django.db import OperationalError
from rest_framework.exceptions import AuthenticationFailed
from rest_framework.response import Response
from rest_framework.views import exception_handler as drf_exception_handler

from goa_runtime.http import DependencyUnavailable, get_json as _get_json
from goa_runtime.identity import get_caller


def ensure_peer(caller, peer_id):
    _get_json(
        settings.ACCOUNT_SERVICE_URL,
        f"/api/v1/account/people?user_id={peer_id}",
        caller.authorization,
        "Account",
    )


def exception_handler(exc, context):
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
    if isinstance(exc, OperationalError):
        return Response(
            {"detail": "Social database is unavailable."},
            status=503,
            headers={"Retry-After": "5"},
        )
    return drf_exception_handler(exc, context)
