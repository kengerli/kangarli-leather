import ipaddress

from django.conf import settings


class RealClientIPMiddleware:
    """Put the visitor's real address into REMOTE_ADDR when behind Render.

    Behind the platform proxy REMOTE_ADDR is the proxy itself, so django-axes
    and django-ratelimit would treat every visitor as one client: eight wrong
    passwords from anyone would lock the whole shop out. Only a header the edge
    overwrites is trusted (see TRUSTED_IP_HEADER) — X-Forwarded-For can be
    prefixed by the client and would let an attacker dodge both limits.
    """

    def __init__(self, get_response):
        self.get_response = get_response
        self.header = settings.TRUSTED_IP_HEADER

    def __call__(self, request):
        if self.header:
            try:
                request.META['REMOTE_ADDR'] = str(
                    ipaddress.ip_address(request.META.get(self.header, '').strip())
                )
            except ValueError:
                pass  # header absent or malformed: keep the socket address
        return self.get_response(request)
