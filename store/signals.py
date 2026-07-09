import logging

from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.db.models import Sum
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver
from django.template.loader import render_to_string

from .models import Product, ProductVariant, StockAlert

logger = logging.getLogger(__name__)


def _notify_waiting_customers(product):
    """Send the branded 'back in stock' email for every pending alert."""
    if product.available_stock <= 0 or not product.is_available:
        return

    pending = StockAlert.objects.filter(product=product, notified=False)
    if not pending.exists():
        return

    # Always link to the live public site, even when sent from a local run.
    base = settings.PUBLIC_SITE_URL.rstrip('/')
    product_url = f"{base}/product/{product.id}/{product.slug}/"
    available = product.available_stock

    for alert in pending:
        name = alert.user.first_name if alert.user and alert.user.first_name else ''
        context = {
            'name': name,
            'product': product,
            'product_url': product_url,
            'available': available,
        }
        text_content = (
            f'Good news{f", {name}" if name else ""}.\n\n'
            f'"{product.name}" by {product.artisan.name} is back in stock '
            f'at {product.price} AZN.\n\n'
            f'Pieces like this rarely stay long: {available} currently available.\n\n'
            f'View it here: {product_url}\n\n'
            f'Happy Trails,\nThe Kangarli Leather Team'
        )
        html_content = render_to_string('store/email/back_in_stock.html', context)
        try:
            msg = EmailMultiAlternatives(
                subject=f'Back in stock — {product.name} | Kangarli Leather',
                body=text_content,
                from_email=settings.DEFAULT_FROM_EMAIL,
                to=[alert.email],
            )
            msg.attach_alternative(html_content, 'text/html')
            msg.send()
            alert.notified = True
            alert.save(update_fields=['notified'])
        except Exception as e:
            logger.error('Stock alert email failed for %s: %s', alert.email, e)


def _sync_legacy_stock(product):
    """
    Keep the legacy Product.stock equal to the sum of its variant stocks, so
    the single number shown in admin/lists is always the real total instead of
    a stale hand-typed value. Uses .update() to avoid re-firing Product signals.
    Products without variants keep their manually entered stock untouched.
    """
    total = product.variants.aggregate(t=Sum('stock'))['t']
    if total is None:
        return
    Product.objects.filter(pk=product.pk).update(stock=total)


@receiver(post_save, sender=ProductVariant)
def variant_stock_changed(sender, instance, **kwargs):
    _sync_legacy_stock(instance.product)
    if instance.stock > 0:
        _notify_waiting_customers(instance.product)


@receiver(post_delete, sender=ProductVariant)
def variant_deleted(sender, instance, **kwargs):
    try:
        _sync_legacy_stock(instance.product)
    except Product.DoesNotExist:
        pass


@receiver(post_save, sender=Product)
def product_stock_changed(sender, instance, **kwargs):
    if instance.stock > 0:
        _notify_waiting_customers(instance)
