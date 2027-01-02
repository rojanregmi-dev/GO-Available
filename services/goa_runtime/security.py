"""Shared browser and API response headers."""


class Harden:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        response.setdefault("Referrer-Policy", "same-origin")
        response["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        response["X-Content-Type-Options"] = "nosniff"
        if request.path.startswith("/api/"):
            response["Cache-Control"] = "no-store"
        return response
