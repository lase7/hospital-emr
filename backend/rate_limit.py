"""Render-aware, per-IP rate limiting built on ``slowapi``.

The key function deliberately does **not** trust the left-most value of
``X-Forwarded-For`` (a header the caller can set). Behind Render / Cloudflare we
prefer the platform-injected client-IP headers and otherwise fall back to the
*last* hop, which is the entry appended by our own trusted proxy.
"""
from starlette.requests import Request

from slowapi import Limiter


def client_ip(request: Request) -> str:
    """Best-effort real client IP, in order of trust.

    ``CF-Connecting-IP`` (Cloudflare) and ``True-Client-IP`` are set by the edge
    and cannot be spoofed by the browser. When only ``X-Forwarded-For`` is
    present we take its *right-most* entry - the one our proxy appended - rather
    than the caller-supplied left-most value. Anything else falls back to the
    socket peer (``request.client``).
    """
    headers = request.headers
    for header in ("cf-connecting-ip", "true-client-ip"):
        value = headers.get(header)
        if value and value.strip():
            return value.strip()

    forwarded = headers.get("x-forwarded-for")
    if forwarded:
        hops = [hop.strip() for hop in forwarded.split(",") if hop.strip()]
        if hops:
            # Right-most hop == added by the closest trusted proxy.
            return hops[-1]

    if request.client is not None:
        return request.client.host
    return "127.0.0.1"


# A single limiter shared by the app (``app.state.limiter``). ``headers_enabled``
# makes slowapi emit ``Retry-After`` / ``X-RateLimit-*`` headers; ``default_limits``
# is left empty so a route is only throttled when it opts in with a decorator
# (``/health`` and the Flutterwave webhook therefore stay unthrottled).
limiter = Limiter(key_func=client_ip, headers_enabled=True, default_limits=[])
