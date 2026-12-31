from django.shortcuts import resolve_url
from django.utils.http import url_has_allowed_host_and_scheme


def safe_referer(request, fallback):
    """The referring page if it is on this site, otherwise the fallback URL."""
    referer = request.META.get('HTTP_REFERER', '')
    if url_has_allowed_host_and_scheme(referer, allowed_hosts={request.get_host()}):
        return referer
    return resolve_url(fallback)
