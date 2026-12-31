import logging

from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.shortcuts import render
from django.utils.translation import gettext as _
from django.views.decorators.http import require_GET
from django_ratelimit.exceptions import Ratelimited

logger = logging.getLogger(__name__)


@require_GET
def healthz(request):
    """Liveness/readiness probe for Render (and uptime monitors).

    Checks the database — the one dependency the app cannot serve without.
    External services (Stripe, Cloudinary, Groq) are deliberately NOT probed:
    their outage degrades features but must not make the platform restart us.
    """
    try:
        with connection.cursor() as cursor:
            cursor.execute('SELECT 1')
            cursor.fetchone()
    except Exception:
        logger.exception('Health check failed: database unreachable')
        return JsonResponse({'status': 'error', 'database': 'unreachable'}, status=503)
    return JsonResponse({'status': 'ok'})


def permission_denied(request, exception=None):
    """403 page; rate-limited requests get a proper 429 (JSON for the APIs)."""
    limited = isinstance(exception, Ratelimited)
    status = 429 if limited else 403
    message = (
        _('Too many requests. Please wait a minute and try again.') if limited
        else _('You do not have access to this page.')
    )
    if limited and (
        request.content_type == 'application/json'
        or 'application/json' in request.headers.get('Accept', '')
        or request.path.startswith('/api/')
    ):
        return JsonResponse(
            {'ok': False, 'success': False, 'message': message, 'error': message},
            status=status,
        )
    return render(request, 'store/error.html', {'error': message}, status=status)


@require_GET
def robots_txt(request):
    """
    Представление, которое отдает файл robots.txt.
    """
    lines = [
        "User-agent: *",           # Для всех роботов
        "Disallow: /admin/",      # Скрыть админку
        "Disallow: /account/",    # Скрыть профили пользователей
        "Disallow: /cart/",       # Скрыть корзину
        "Disallow: /orders/",     # Скрыть заказы
        "Disallow: /search?",     # Скрыть поиск/фильтры
        "",
        "# Разрешить индексацию статики",
        "Allow: /static/",
        "",
        f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}",
    ]
    content = "\n".join(lines)
    return HttpResponse(content, content_type="text/plain; charset=utf-8")