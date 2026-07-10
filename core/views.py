import logging

from django.db import connection
from django.http import HttpResponse, JsonResponse
from django.views.decorators.http import require_GET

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


@require_GET
def robots_txt(request):
    """
    Представление, которое отдает файл robots.txt.
    """
    lines = [
        "User-agent: *",           # Для всех роботов
        "Disallow: /admin/",      # Скрыть админку
        "Disallow: /accounts/",   # Скрыть профили пользователей
        "Disallow: /cart/",       # Скрыть корзину
        "Disallow: /search?",     # Скрыть поиск/фильтры
        "",
        "# Разрешить индексацию статики",
        "Allow: /static/",
        "",
        f"Sitemap: {request.build_absolute_uri('/sitemap.xml')}",
    ]
    content = "\n".join(lines)
    return HttpResponse(content, content_type="text/plain; charset=utf-8")