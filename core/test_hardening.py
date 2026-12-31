"""Regression tests for the security and checkout audit."""
import io
import json
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth.models import User
from django.test import RequestFactory, SimpleTestCase, TestCase, override_settings
from django.urls import reverse
from PIL import Image

from core.middleware import RealClientIPMiddleware
from orders.models import Order, OrderItem
from store.models import Artisan, Category, Favorite, Product, ProductVariant
from store.tryon import TryOnError, clean_photo

CHECKOUT = {'first_name': 'A', 'last_name': 'B', 'email': 'a@example.com',
            'city': 'Baku', 'address': 'Nizami street 123'}


class ClientIPTests(SimpleTestCase):
    def _addr(self, value):
        request = RequestFactory().get('/', HTTP_CF_CONNECTING_IP=value)
        RealClientIPMiddleware(lambda r: None)(request)
        return request.META['REMOTE_ADDR']

    @override_settings(TRUSTED_IP_HEADER='HTTP_CF_CONNECTING_IP')
    def test_trusted_header_is_used_and_garbage_ignored(self):
        self.assertEqual(self._addr('203.0.113.7'), '203.0.113.7')
        self.assertEqual(self._addr('nope'), '127.0.0.1')

    @override_settings(TRUSTED_IP_HEADER='')
    def test_header_ignored_when_not_configured(self):
        self.assertEqual(self._addr('203.0.113.7'), '127.0.0.1')


class PhotoTests(SimpleTestCase):
    def test_reencodes_real_image_and_rejects_disguised_file(self):
        buf = io.BytesIO()
        Image.new('RGBA', (10, 10)).save(buf, 'PNG')
        self.assertTrue(clean_photo(buf.getvalue()).startswith(b'\xff\xd8'))
        with self.assertRaises(TryOnError):
            clean_photo(b'<svg onload="alert(1)"/>')


class ShopHardeningTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user('buyer', 'buyer@example.com', 'pass')
        self.client.force_login(self.user)
        self.product = Product.objects.create(
            category=Category.objects.create(name='Belts', slug='belts'),
            artisan=Artisan.objects.create(name='A', region='Baku', description='x'),
            name='Belt', slug='belt', price=Decimal('100'), is_engravable=True,
        )
        # Letter size on a belt: not in the cm list inferred from the category
        self.variant = ProductVariant.objects.create(
            product=self.product, size='M', stock=2)

    def add(self, engraving='', quantity=1):
        return self.client.post(
            reverse('cart:cart_add', args=[self.product.id]),
            {'quantity': quantity, 'size': 'M', 'engraving': engraving})

    def cart(self):
        return self.client.session.get('cart', {})

    def order(self, **kwargs):
        order = Order.objects.create(user=self.user, **CHECKOUT, **kwargs)
        OrderItem.objects.create(
            order=order, product=self.product, price=100, quantity=1, size='M')
        session = self.client.session
        session['order_id'] = order.id
        session.save()
        return order

    def test_stocked_size_outside_inferred_list_is_buyable(self):
        self.add()
        self.assertEqual(len(self.cart()), 1)

    def test_in_stock_sizes_are_offered_first(self):
        ProductVariant.objects.create(product=self.product, size='85', stock=0)
        self.assertEqual([v for v, _ in self.product.offered_sizes()], ['M', '85'])

    def test_slash_in_engraving_does_not_break_cart(self):
        self.add('F/K')
        self.assertEqual(self.client.get(reverse('cart:cart_detail')).status_code, 200)
        key = next(iter(self.cart()))
        self.client.post(reverse('cart:cart_remove', args=[key]))
        self.assertEqual(self.cart(), {})

    def test_engraved_lines_share_one_stock(self):
        for text in 'ABC':
            self.add(text, quantity=2)
        self.assertEqual(sum(i['quantity'] for i in self.cart().values()), 2)

    def test_checkout_sums_engraved_lines_against_stock(self):
        self.add('A')
        self.add('B')
        ProductVariant.objects.filter(pk=self.variant.pk).update(stock=1)
        self.client.post(reverse('orders:order_create'), CHECKOUT)
        self.assertFalse(Order.objects.exists())

    def test_order_uses_live_price(self):
        self.add()
        Product.objects.filter(pk=self.product.pk).update(price=150)
        self.client.post(reverse('orders:order_create'), CHECKOUT)
        self.assertEqual(OrderItem.objects.get().price, Decimal('150'))

    def test_checkout_total_includes_delivery(self):
        self.add()
        context = self.client.get(reverse('orders:order_create')).context
        self.assertEqual(context['total_with_delivery'], Decimal('115'))

    def test_paid_order_cannot_be_charged_again(self):
        self.order(paid=True)
        with patch('orders.views.stripe.checkout.Session.create') as create:
            self.client.post(reverse('orders:payment_process'))
        create.assert_not_called()

    def test_retry_expires_previous_checkout_session(self):
        self.order()
        with patch('orders.views.stripe.checkout.Session') as session:
            session.create.return_value = MagicMock(id='cs_1', url='https://stripe.test/')
            self.client.post(reverse('orders:payment_process'))
            session.expire.assert_not_called()
            self.client.post(reverse('orders:payment_process'))
            session.expire.assert_called_once_with('cs_1')

    def test_payment_error_details_are_not_shown(self):
        self.order()
        with patch('orders.views.stripe.checkout.Session.create',
                   side_effect=Exception('sk_test_secret')):
            response = self.client.post(reverse('orders:payment_process'))
        self.assertNotContains(response, 'sk_test_secret', status_code=502)

    def test_delayed_payment_fulfils_only_once_money_arrives(self):
        order = self.order()

        def deliver(kind, status):
            event = MagicMock(type=kind)
            event.data.object.client_reference_id = order.id
            event.data.object.payment_status = status
            with patch('orders.webhooks.stripe.Webhook.construct_event', return_value=event), \
                    patch('orders.webhooks.send_premium_invoice'):
                self.client.post(reverse('orders:stripe_webhook'), b'{}',
                                 content_type='application/json')
            order.refresh_from_db()
            self.variant.refresh_from_db()

        deliver('checkout.session.completed', 'unpaid')
        self.assertEqual((order.paid, self.variant.stock), (False, 2))
        deliver('checkout.session.async_payment_succeeded', 'paid')
        self.assertEqual((order.paid, self.variant.stock), (True, 1))

    def test_favorite_requires_post(self):
        url = reverse('store:toggle_favorite', args=[self.product.id])
        self.assertEqual(self.client.get(url).status_code, 405)
        response = self.client.post(url, HTTP_REFERER='https://evil.example/')
        self.assertTrue(Favorite.objects.exists())
        self.assertEqual(response.url, reverse('store:wishlist'))

    def test_non_finite_price_filter_does_not_crash(self):
        for value in ('nan', 'inf', '1e999', 'abc'):
            response = self.client.get(reverse('store:product_list'), {'min_price': value, 'max_price': value})
            self.assertEqual(response.status_code, 200)

    @override_settings(RATELIMIT_ENABLE=True, CACHES={
        'default': {'BACKEND': 'django.core.cache.backends.locmem.LocMemCache'}})
    def test_newsletter_is_rate_limited_with_json_429(self):
        for i in range(6):
            response = self.client.post(
                reverse('store:newsletter_api'), json.dumps({'email': f'a{i}@example.com'}),
                content_type='application/json')
        self.assertEqual(response.status_code, 429)
        self.assertIn('message', response.json())
