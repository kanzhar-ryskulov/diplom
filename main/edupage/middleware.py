"""Additional browser-side protections for the server-rendered application."""


class FrontendSecurityHeadersMiddleware:
    CONTENT_SECURITY_POLICY = (
        "default-src 'self'; "
        "base-uri 'self'; "
        "object-src 'none'; "
        "frame-ancestors 'none'; "
        "form-action 'self'; "
        "img-src 'self' data: blob:; "
        "font-src 'self' https://cdn.jsdelivr.net data:; "
        "style-src 'self' https://cdn.jsdelivr.net 'unsafe-inline'; "
        "script-src 'self' https://cdn.jsdelivr.net; "
        "connect-src 'self'"
    )

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        response = self.get_response(request)
        # Django Admin uses inline scripts; keep its own built-in headers and
        # escaping protections while applying CSP to the school application.
        if not request.path_info.startswith("/admin/"):
            response.setdefault("Content-Security-Policy", self.CONTENT_SECURITY_POLICY)
        response.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        response.setdefault("X-Permitted-Cross-Domain-Policies", "none")
        if response.get("Content-Type", "").startswith("text/html"):
            response["Cache-Control"] = "private, no-store, max-age=0"
        return response
