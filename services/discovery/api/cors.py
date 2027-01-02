from django.conf import settings
from django.http import HttpResponse


class CorsMiddleware:
    """Allow the local web app to call Discovery during development."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method == "OPTIONS" and self._origin(request):
            response = HttpResponse(status=204)
        else:
            response = self.get_response(request)
        origin = self._origin(request)
        if origin:
            response["Access-Control-Allow-Origin"] = origin
            headers = "Authorization, Content-Type, X-Request-ID, Idempotency-Key"
            if settings.ALLOW_DEV_AUTH_HEADER:
                headers += ", X-Supabase-User-Id"
            response["Access-Control-Allow-Headers"] = headers
            response["Access-Control-Allow-Methods"] = (
                "GET, POST, PUT, PATCH, DELETE, OPTIONS"
            )
            response["Access-Control-Expose-Headers"] = "X-Request-ID"
            response["Vary"] = "Origin"
        return response

    def _origin(self, request):
        origin = request.headers.get("Origin")
        if origin in settings.CORS_ALLOWED_ORIGINS:
            return origin
        return None
