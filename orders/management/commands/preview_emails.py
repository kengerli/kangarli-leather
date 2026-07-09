"""
Send a preview of every customer email to one address, so you can see how each
looks in a real inbox. Previews go ONLY to --to, never to real customers.

Covers:
  1. Purchase confirmation / receipt   (orders/email/invoice.html)
  2. Back in stock notification         (store/email/back_in_stock.html)
  3. Leather-care follow-up (1 week)    (orders/email/care_followup.html)

    python manage.py preview_emails --to you@example.com
    python manage.py preview_emails --to you@example.com --order-id 38 --product-id 70

Order-based previews need at least one existing Order (with items); the stock
preview needs at least one Product. Pass ids to pick specific ones, otherwise
the newest order and the first available product are used.
"""
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.core.management.base import BaseCommand, CommandError
from django.template.loader import render_to_string

from orders.models import Order
from store.models import Product


class Command(BaseCommand):
    help = 'Send a preview of all customer emails to a single address.'

    def add_arguments(self, parser):
        parser.add_argument('--to', default=settings.DEFAULT_FROM_EMAIL,
                            help='Recipient for all previews (default: DEFAULT_FROM_EMAIL).')
        parser.add_argument('--order-id', type=int, default=None,
                            help='Order to use for receipt + care previews.')
        parser.add_argument('--product-id', type=int, default=None,
                            help='Product to use for the back-in-stock preview.')

    def _pick_order(self, order_id):
        if order_id is not None:
            try:
                return Order.objects.get(pk=order_id)
            except Order.DoesNotExist:
                raise CommandError(f'Order #{order_id} not found.')
        order = Order.objects.order_by('-id').first()
        if order is None:
            raise CommandError('No orders exist yet — create one or pass --order-id.')
        return order

    def _pick_product(self, product_id):
        if product_id is not None:
            try:
                return Product.objects.get(pk=product_id)
            except Product.DoesNotExist:
                raise CommandError(f'Product #{product_id} not found.')
        product = (Product.objects.filter(is_available=True).first()
                   or Product.objects.first())
        if product is None:
            raise CommandError('No products exist yet — pass --product-id.')
        return product

    def _send(self, subject, text_body, html_body, to):
        msg = EmailMultiAlternatives(
            subject=subject,
            body=text_body,
            from_email=settings.DEFAULT_FROM_EMAIL,
            to=[to],
        )
        msg.attach_alternative(html_body, 'text/html')
        msg.send()

    def handle(self, *args, **options):
        to = options['to']
        if not to:
            raise CommandError('No recipient — pass --to you@example.com.')

        order = self._pick_order(options['order_id'])
        product = self._pick_product(options['product_id'])
        base = settings.PUBLIC_SITE_URL.rstrip('/')

        # 1. Purchase confirmation / receipt
        self._send(
            subject=f'[PREVIEW] Receipt for Order #{order.id} | Kangarli Leather',
            text_body=f'Receipt preview for order #{order.id}.',
            html_body=render_to_string('orders/email/invoice.html', {'order': order}),
            to=to,
        )

        # 2. Back in stock
        product_url = f'{base}/product/{product.id}/{product.slug}/'
        self._send(
            subject=f'[PREVIEW] Back in stock — {product.name} | Kangarli Leather',
            text_body=f'Back-in-stock preview for {product.name}.',
            html_body=render_to_string('store/email/back_in_stock.html', {
                'name': order.first_name,
                'product': product,
                'product_url': product_url,
                'available': product.available_stock or 1,
            }),
            to=to,
        )

        # 3. Care follow-up (one week after delivery)
        care_url = f'{base}/care/'
        self._send(
            subject='[PREVIEW] Caring for your Kangarli leather',
            text_body='Care follow-up preview.',
            html_body=render_to_string('orders/email/care_followup.html', {
                'order': order,
                'care_url': care_url,
            }),
            to=to,
        )

        self.stdout.write(self.style.SUCCESS(
            f'Sent 3 preview emails to {to} '
            f'(receipt: order #{order.id}, stock: "{product.name}", care follow-up).'
        ))
