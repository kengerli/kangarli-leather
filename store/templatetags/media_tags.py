"""Template filters for storefront photos."""
from django import template

from store import showcase

register = template.Library()

_UPLOAD = '/image/upload/'


@register.filter
def photo(url, width):
    """Ask Cloudinary for a photo at the needed width, in the best format.

    Originals run up to several megabytes. Any other storage (local media in
    development) has no resizing, so its URL is returned unchanged.
    """
    url = str(url)
    if 'res.cloudinary.com' not in url or _UPLOAD not in url:
        return url
    return url.replace(_UPLOAD, f'{_UPLOAD}f_auto,q_auto,c_limit,w_{int(width)}/', 1)


@register.filter
def cutout(product):
    return showcase.cutout_url(product)


@register.filter
def macro(product):
    return showcase.macro_url(product)
