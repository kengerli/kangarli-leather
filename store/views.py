from django.shortcuts import render, get_object_or_404, redirect
from django.urls import reverse
from .models import Category, Product, Artisan, Newsletter, Favorite, Review, StockAlert, TryOnRequest
from .tryon import (
    get_backend, get_or_create_mannequin_tryon,
    MANNEQUINS, MANNEQUIN_KEYS, DEFAULT_MANNEQUIN, get_mannequin,
)
from django.core.files.base import ContentFile
from cart.forms import CartAddProductForm
from django.db.models import Count, Q
from django.contrib import messages
from django.views.decorators.http import require_POST, require_GET
import json
from django.http import JsonResponse
from django.views.decorators.csrf import csrf_protect
from cart.cart import Cart
from django.conf import settings
from .forms import ReviewForm
from orders.models import OrderItem
from django.core.paginator import Paginator
from django.template.loader import render_to_string
from django.contrib.auth.decorators import login_required
from django.http import HttpResponseRedirect
import groq
import logging
import math
from django.core.exceptions import ValidationError
from django.core.validators import validate_email
from django_ratelimit.decorators import ratelimit
from core.http import safe_referer
from django.utils.translation import gettext as _
from . import stylist
from .showcase import HOME_LEAD, HOME_MAKER, HOME_PAIR, cutout_url, fit_url
from .templatetags.media_tags import photo
from .tryon import clean_photo, TryOnError

logger = logging.getLogger(__name__)


def _is_email(value):
    try:
        validate_email(value)
    except ValidationError:
        return False
    return True


def _price_param(raw):
    """A finite number from the query string, or None ('nan'/'inf' crash the ORM)."""
    try:
        value = float(raw)
    except (TypeError, ValueError):
        return None
    return value if math.isfinite(value) and abs(value) < 1e8 else None


# ==================== STORE VIEWS ====================

RECENTLY_VIEWED_KEY = 'recently_viewed'
RECENTLY_VIEWED_MAX = 8


def _push_recently_viewed(session, product_id):
    """Remember a product view in the session, newest first, capped."""
    ids = [pid for pid in session.get(RECENTLY_VIEWED_KEY, []) if pid != product_id]
    ids.insert(0, product_id)
    session[RECENTLY_VIEWED_KEY] = ids[:RECENTLY_VIEWED_MAX]


def _recently_viewed_products(session, exclude_id=None, limit=4):
    """Products from the session history, in visit order, most recent first."""
    ids = [pid for pid in session.get(RECENTLY_VIEWED_KEY, []) if pid != exclude_id][:limit]
    if not ids:
        return []
    products = (
        Product.objects.filter(id__in=ids, is_available=True)
        .prefetch_related('variants', 'gallery')
    )
    by_id = {p.id: p for p in products}
    return [by_id[pid] for pid in ids if pid in by_id]


def _stocked_categories():
    """Categories that hold at least one listed piece, biggest first."""
    return (
        Category.objects
        .annotate(piece_count=Count('products', filter=Q(products__is_available=True)))
        .filter(piece_count__gt=0)
        .order_by('-piece_count', 'name')
    )


def home(request):
    """Editorial landing page. The catalog itself lives at /shop/."""
    # The catalog used to be here: keep old filter, search and page links alive.
    if any(key in request.GET for key in ('q', 'min_price', 'max_price', 'sort_by', 'page')):
        return redirect(f"{reverse('store:product_list')}?{request.GET.urlencode()}", permanent=True)

    listed = Product.objects.filter(is_available=True).select_related('category', 'artisan')
    placed = {p.slug: p for p in listed.filter(slug__in=(HOME_LEAD, *HOME_PAIR))}

    # One pass over the newest pieces: a preview for every category, plus the
    # three latest arrivals, each from a different category.
    previews, recent = {}, []
    for product in listed.exclude(image='').order_by('-created', '-id'):
        shown = previews.get(product.category_id)
        if shown is None:
            if len(recent) < 3 and product.slug not in placed:
                recent.append(product)
            previews[product.category_id] = product
        elif not cutout_url(shown) and cutout_url(product):
            previews[product.category_id] = product  # cut-outs sit best on dark

    categories = list(_stocked_categories())
    for category in categories:
        category.preview = previews.get(category.pk)

    return render(request, 'store/home.html', {
        'lead': placed.get(HOME_LEAD),
        'pair': [placed[slug] for slug in HOME_PAIR if slug in placed],
        'categories': categories,
        'maker': Artisan.objects.filter(slug=HOME_MAKER).exclude(image='').first(),
        'recent': recent,
        'total': listed.count(),
    })


def product_list(request, category_slug=None):
    """Display list of products with filtering, searching, and sorting"""
    category = None
    categories = _stocked_categories()
    products = (
        Product.objects.select_related('category', 'artisan')
        .prefetch_related('variants', 'gallery')
        .filter(is_available=True)
    )
    search_query = None

    if category_slug:
        category = get_object_or_404(Category, slug=category_slug)
        products = (
            products.filter(category__in=category.children.all()) |
            products.filter(category=category)
        )

    min_price = _price_param(request.GET.get('min_price'))
    max_price = _price_param(request.GET.get('max_price'))
    if min_price is not None:
        products = products.filter(price__gte=min_price)
    if max_price is not None:
        products = products.filter(price__lte=max_price)

    query = request.GET.get('q')
    if query:
        search_query = query
        products = products.filter(
            Q(name__icontains=query) |
            Q(description__icontains=query) |
            Q(category__name__icontains=query) |
            Q(artisan__name__icontains=query)
        )

    sort_by = request.GET.get('sort_by')
    if sort_by == 'price_asc':
        products = products.order_by('price', '-id')  # -id keeps pages stable on ties
    elif sort_by == 'price_desc':
        products = products.order_by('-price', '-id')
    else:
        products = products.order_by('-created', '-id')

    products = products.distinct()

    paginator = Paginator(products, 12)
    page_obj = paginator.get_page(request.GET.get('page'))

    favorite_product_ids = []
    if request.user.is_authenticated:
        favorite_product_ids = Favorite.objects.filter(
            user=request.user
        ).values_list('product_id', flat=True)

    # Infinite scroll: AJAX requests get only the cards fragment
    if request.headers.get('x-requested-with') == 'XMLHttpRequest':
        html = render_to_string('store/product/_cards.html', {
            'products': page_obj,
            'favorite_product_ids': favorite_product_ids,
        }, request=request)
        return JsonResponse({
            'html': html,
            'has_next': page_obj.has_next(),
        })

    return render(request, 'store/product/list.html', {
        'category': category,
        'categories': categories,
        'products': page_obj,
        'search_query': search_query,
        'favorite_product_ids': favorite_product_ids,
    })


@login_required
def wishlist(request):
    """Standalone wishlist page: the user's favorites as full product cards."""
    products = (
        Product.objects.filter(favorited_by__user=request.user, is_available=True)
        .select_related('category', 'artisan')
        .prefetch_related('variants', 'gallery')
        .order_by('-favorited_by__created_at')
    )
    products = list(products)
    return render(request, 'store/wishlist.html', {
        'products': products,
        'favorite_product_ids': [p.id for p in products],
    })


def product_detail(request, id, slug):
    """Display product detail page — ЕДИНСТВЕННАЯ версия этой функции"""
    product = get_object_or_404(
        Product.objects.select_related('category', 'artisan').prefetch_related('gallery'),
        id=id,
        slug=slug,
        is_available=True
    )

    cart_product_form = CartAddProductForm(product=product)
    reviews = product.reviews.all()

    # Проверка: купил ли пользователь этот товар
    has_bought = False
    if request.user.is_authenticated:
        has_bought = OrderItem.objects.filter(
            order__user=request.user,
            order__paid=True,
            product=product
        ).exists()

    # Обработка формы отзыва (один отзыв на пользователя — повторный обновляет старый)
    if request.method == 'POST' and has_bought:
        review_form = ReviewForm(data=request.POST)
        if review_form.is_valid():
            Review.objects.update_or_create(
                product=product,
                user=request.user,
                defaults={
                    'content': review_form.cleaned_data['content'],
                    'rating': review_form.cleaned_data['rating'],
                },
            )
            messages.success(request, 'Thank you! Your review has been published.')
            return redirect('store:product_detail', id=product.id, slug=product.slug)
    else:
        review_form = ReviewForm()

    # Проверка: в избранном ли товар
    is_favorite = False
    if request.user.is_authenticated:
        is_favorite = Favorite.objects.filter(
            user=request.user,
            product=product
        ).exists()

    # Recently viewed: read the strip first (excluding this product),
    # then record the current visit for the next page.
    recently_viewed = _recently_viewed_products(request.session, exclude_id=product.id)
    _push_recently_viewed(request.session, product.id)

    return render(request, 'store/product/detail.html', {
        'product': product,
        'cart_product_form': cart_product_form,
        'reviews': reviews,
        'review_form': review_form,
        'has_bought': has_bought,
        'is_favorite': is_favorite,
        'engraving_fee': settings.ENGRAVING_FEE,
        'recently_viewed': recently_viewed,
        'fit_jacket': fit_url(product, 'jacket'),
        'fit_hat': fit_url(product, 'hat'),
        # The AI engine only knows clothes, and its demo mode is not worth showing
        'tryon_live': settings.TRYON_BACKEND != 'mock' and 'jacket' in product.category.slug,
        'more_from_artisan': (
            product.artisan.products.filter(is_available=True).exclude(id=product.id)
            .prefetch_related('variants', 'gallery')[:4]
        ),
    })


@require_POST
@ratelimit(key='ip', rate='5/m', method='POST', block=True)
def tryon_create(request, product_id):
    """Virtual try-on: take a customer photo, return the garment on them.

    The actual engine is pluggable (see store/tryon.py + TRYON_BACKEND). The
    default 'mock' backend composites locally so the flow works with no API key.
    """
    product = get_object_or_404(Product, id=product_id, is_available=True)

    upload = request.FILES.get('person_image')
    if not upload:
        return JsonResponse({'ok': False, 'error': 'Please choose a photo of yourself.'}, status=400)
    if not (upload.content_type or '').startswith('image/'):
        return JsonResponse({'ok': False, 'error': 'That file is not an image.'}, status=400)
    if upload.size > 8 * 1024 * 1024:
        return JsonResponse({'ok': False, 'error': 'Image is too large (max 8 MB).'}, status=400)
    if not product.image:
        return JsonResponse({'ok': False, 'error': 'This product has no base image to try on.'}, status=400)

    # The browser-supplied content type proves nothing: decode the file and keep
    # only a re-encoded JPEG (drops any payload and the photo's GPS metadata).
    try:
        person_bytes = clean_photo(upload.read())
    except TryOnError as exc:
        return JsonResponse({'ok': False, 'error': str(exc)}, status=400)

    tryon = TryOnRequest(
        product=product,
        user=request.user if request.user.is_authenticated else None,
        person_image=ContentFile(person_bytes, name='person.jpg'),
    )
    tryon.save()

    backend = get_backend()
    tryon.backend = getattr(backend, 'name', '')
    try:
        garment_bytes = product.image.read()
        result_bytes = backend.run(person_bytes, garment_bytes)
        tryon.result_image.save(f'tryon_{tryon.pk}.jpg', ContentFile(result_bytes), save=False)
        tryon.status = 'done'
        tryon.save(update_fields=['result_image', 'status', 'backend'])
        return JsonResponse({'ok': True, 'result_url': tryon.result_image.url})
    except Exception as exc:
        tryon.status = 'failed'
        tryon.error = str(exc)
        tryon.save(update_fields=['status', 'error', 'backend'])
        return JsonResponse(
            {'ok': False, 'error': 'Try-on could not be generated. Try another photo.'},
            status=500,
        )


@require_GET
@ratelimit(key='ip', rate='30/m', method='GET', block=True)
def mannequin_tryon(request, product_id):
    """See a product on a fixed studio model — no photo upload needed.

    The result for each (product, mannequin) pair is generated once and cached,
    so this endpoint just returns the stored image URL on every later call.
    The engine is the same pluggable backend as the photo flow (TRYON_BACKEND).
    """
    product = get_object_or_404(Product, id=product_id, is_available=True)

    key = request.GET.get('m') or DEFAULT_MANNEQUIN
    if key not in MANNEQUIN_KEYS:
        return JsonResponse({'ok': False, 'error': 'Unknown model.'}, status=400)
    if not product.image:
        return JsonResponse({'ok': False, 'error': 'This product has no base image.'}, status=400)

    # ?refresh=1 forces a fresh render (e.g. after swapping the mannequin photo).
    # Staff only: every render costs an API call once a real engine is connected.
    force = request.user.is_staff and request.GET.get('refresh') in ('1', 'true', 'yes')
    row = get_or_create_mannequin_tryon(product, key, regenerate=force)
    if row.status == 'done' and row.result_image:
        return JsonResponse({
            'ok': True,
            'mannequin': key,
            'label': (get_mannequin(key) or {}).get('label', key),
            'result_url': row.result_image.url,
            'backend': row.backend,
        })
    # Surface the real reason in DEBUG so it's easy to diagnose during testing.
    detail = row.error if (settings.DEBUG and row.error) else 'Preview could not be generated.'
    return JsonResponse({'ok': False, 'error': detail}, status=500)


@require_POST
@ratelimit(key='ip', rate='10/m', method='POST', block=True)
def stock_alert_subscribe(request, product_id):
    """'Notify me when back in stock' — works for guests and logged-in users."""
    product = get_object_or_404(Product, id=product_id)
    email = request.POST.get('email', '').strip().lower()
    if request.user.is_authenticated and not email:
        email = request.user.email

    if not _is_email(email):
        messages.error(request, 'Please enter a valid email address.')
    else:
        alert, created = StockAlert.objects.get_or_create(
            product=product,
            email=email,
            defaults={'user': request.user if request.user.is_authenticated else None},
        )
        if created or alert.notified:
            # re-arm an old alert if the item sold out again
            alert.notified = False
            alert.save(update_fields=['notified'])
            messages.success(request, f'We will email you when "{product.name}" returns.')
        else:
            messages.info(request, 'You are already on the waiting list for this piece.')

    return redirect('store:product_detail', id=product.id, slug=product.slug)


@login_required
@require_POST
def toggle_favorite(request, product_id):
    product = get_object_or_404(Product, id=product_id)
    favorite, created = Favorite.objects.get_or_create(
        user=request.user,
        product=product
    )
    if not created:
        favorite.delete()
        messages.info(request, f'"{product.name}" removed from your wishlist.')
    else:
        messages.success(request, f'"{product.name}" added to your wishlist.')

    return HttpResponseRedirect(safe_referer(request, 'store:wishlist'))


# ==================== API ENDPOINTS ====================

@require_GET
@ratelimit(key='ip', rate='120/m', method='GET', block=True)
def search_autocomplete(request):
    """Autocomplete suggestions for search"""
    query = request.GET.get('q', '').strip()
    if len(query) < 2:
        return JsonResponse({'results': []})

    products = Product.objects.filter(
        Q(name__icontains=query) | Q(description__icontains=query),
        is_available=True
    )[:6]

    return JsonResponse({
        'results': [{'id': p.id, 'name': p.name} for p in products]
    })


@require_POST
@csrf_protect
@ratelimit(key='ip', rate='5/m', method='POST', block=True)
def newsletter_subscribe(request):
    """Newsletter subscription via AJAX"""
    try:
        data = json.loads(request.body)
        email = data.get('email', '').strip().lower()

        if not _is_email(email):
            return JsonResponse({
                'success': False,
                'message': 'Please enter a valid email address'
            }, status=400)

        if Newsletter.objects.filter(email=email).exists():
            return JsonResponse({
                'success': False,
                'message': 'This email is already subscribed'
            }, status=400)

        Newsletter.objects.create(email=email)
        return JsonResponse({'success': True, 'message': 'Successfully subscribed!'})

    except json.JSONDecodeError:
        return JsonResponse({'success': False, 'message': 'Invalid request'}, status=400)
    except Exception:
        return JsonResponse({
            'success': False,
            'message': 'An error occurred. Please try again.'
        }, status=500)



# ==================== AI STYLIST ====================

def ai_stylist(request):
    """Render AI Stylist chat page"""
    return render(request, 'store/ai_stylist.html')


@require_POST
@csrf_protect
@login_required
@ratelimit(key='user', rate='15/m', method='POST', block=True)
def ai_stylist_api(request):
    """One turn of the conversation with Fiko (see store/stylist.py)."""
    if not settings.GROQ_API_KEY:
        return JsonResponse({'success': False, 'message': _('Fiko is away right now. Please try later.')}, status=503)

    try:
        data = json.loads(request.body)
        message = data['message'].strip()
        history = data.get('history', [])
    except (ValueError, KeyError, TypeError, AttributeError):
        return JsonResponse({'success': False, 'message': _('Something went wrong.')}, status=400)
    if not message or not isinstance(history, list):
        return JsonResponse({'success': False, 'message': _('Write a few words first.')}, status=400)
    if len(message) > 1000:
        return JsonResponse({'success': False, 'message': _('That is a little long. Try a shorter message.')}, status=400)

    history = stylist.clean_history(history)
    budget = stylist.conversation_budget(message, history)
    products, met = stylist.shelf(budget)
    try:
        reply = stylist.ask([
            {'role': 'system', 'content': stylist.system_prompt(products, budget, met)},
            *history,
            {'role': 'user', 'content': message},
        ])
    except groq.RateLimitError:
        return JsonResponse({
            'success': False,
            'message': _('Fiko is with other customers. Try again in a minute.'),
        }, status=429)
    except Exception:
        logger.exception('AI stylist request failed')
        return JsonResponse({
            'success': False,
            'message': _('Fiko is away right now. Please try later.'),
        }, status=502)

    text, named = stylist.resolve(reply, products)
    if not text:
        logger.warning('AI stylist returned an empty reply')
        return JsonResponse({'success': False, 'message': _('Something went wrong.')}, status=502)
    return JsonResponse({
        'success': True,
        'reply': text,
        'products': [{
            'id': p.id,
            'name': p.name,
            'price': str(p.price),
            'image': photo(p.image.url, 500) if p.image else None,
            'url': p.get_absolute_url(),
        } for p in named],
        'look': _look(named),
    })


def _look(products):
    """The jacket and hat among these products, on the studio model."""
    jacket = next((p for p in products if fit_url(p, 'jacket')), None)
    hat = next((p for p in products if fit_url(p, 'hat')), None)
    if not jacket:
        return None
    query = f'?jacket={jacket.id}' + (f'&hat={hat.id}' if hat else '')
    return {
        'jacket': fit_url(jacket, 'jacket'),
        'hat': fit_url(hat, 'hat') if hat else '',
        'url': reverse('store:fitting_room') + query,
    }


@require_GET
def fitting_room(request):
    """Jackets and hats on the studio model, in any combination."""
    def rack(kind):
        pieces = Product.objects.filter(is_available=True).select_related('category').prefetch_related('variants')
        return [
            {'product': p, 'fit': fit_url(p, kind)}
            for p in pieces.order_by('price') if fit_url(p, kind)
        ]

    def chosen(items, value):
        return next((i for i in items if str(i['product'].id) == value), None)

    jackets, hats = rack('jacket'), rack('hat')
    return render(request, 'store/fitting_room.html', {
        'jackets': jackets,
        'hats': hats,
        'jacket': chosen(jackets, request.GET.get('jacket')) or (jackets[0] if jackets else None),
        'hat': chosen(hats, request.GET.get('hat')),
    })


def custom_404(request, exception):
    return render(request, 'store/404.html', status=404)

def leather_care(request):
    return render(request, 'store/leather_care.html')
from django.core.mail import EmailMessage

@ratelimit(key='ip', rate='5/m', method='POST', block=True)
def contact(request):
    if request.method == 'POST':
        try:
            data = json.loads(request.body)
            name = data.get('name', '').strip()
            email = data.get('email', '').strip()
            subject = data.get('subject', 'General Inquiry').strip()
            message = data.get('message', '').strip()

            # Header fields must stay on one line
            name = ' '.join(name.split())[:100]
            subject = ' '.join(subject.split())[:150]

            if not all([name, message]) or not _is_email(email):
                return JsonResponse({'success': False, 'message': 'Please fill in all fields.'}, status=400)

            email_body = f"""
New contact form submission — Kangarli Leather
{'─' * 40}

Name:     {name}
Email:    {email}
Subject:  {subject}

Message:
{message}

{'─' * 40}
Sent via kangarli.az contact form
            """

            msg = EmailMessage(
                subject=f'[Kangarli] {subject} — from {name}',
                body=email_body,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[settings.CONTACT_EMAIL],
                reply_to=[email],
            )
            msg.send()

            return JsonResponse({'success': True})

        except Exception:
            logger.exception('Contact form failed')
            return JsonResponse({'success': False, 'message': 'Something went wrong. Please try again.'}, status=500)

    return render(request, 'store/contact.html')

def about(request):
    return render(request, 'store/about.html')


def maison(request):
    """The Maison — editorial page presenting in-house masters and curated partners."""
    artisans = Artisan.objects.all()
    masters = artisans.filter(is_partner=False)
    partners = artisans.filter(is_partner=True)
    return render(request, 'store/maison.html', {
        'masters': masters,
        'partners': partners,
    })