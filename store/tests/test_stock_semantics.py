"""
Регрессионные тесты исправления стока (июнь 2026).

Раньше размер без своего ProductVariant тихо падал на legacy product.stock,
из-за чего работали две рассинхронизированные системы стока и магазин
перепродавал товар. Теперь: есть варианты -> продаём только размеры,
у которых есть свой вариант; legacy stock используется только для
товаров вообще без вариантов.
"""
from decimal import Decimal
from django.test import TestCase, RequestFactory
from django.contrib.sessions.backends.db import SessionStore

from store.models import Category, Artisan, Product, ProductVariant
from cart.cart import Cart


def make_request_with_session():
    request = RequestFactory().get('/')
    request.session = SessionStore()
    request.session.create()
    return request


class NewStockSemanticsTests(TestCase):
    def setUp(self):
        artisan = Artisan.objects.create(name="A", region="Baku", description="x")
        category = Category.objects.create(name="Leather Jackets", slug="jackets-test")
        self.product = Product.objects.create(
            category=category, artisan=artisan,
            name="Jacket", slug="jacket-test",
            price=Decimal("500.00"), stock=99,  # legacy намеренно врёт
        )
        ProductVariant.objects.create(product=self.product, size="M", stock=2)

    def test_size_without_variant_is_not_sellable(self):
        """Размер без варианта нельзя положить в корзину (раньше брал legacy=99)."""
        cart = Cart(make_request_with_session())
        qty = cart.add(self.product, quantity=5, size="S")
        self.assertEqual(qty, 0)
        self.assertEqual(len(cart), 0)

    def test_existing_variant_still_caps_correctly(self):
        cart = Cart(make_request_with_session())
        qty = cart.add(self.product, quantity=5, size="M")
        self.assertEqual(qty, 2)

    def test_sellable_stock_helper(self):
        self.assertEqual(self.product.sellable_stock("M"), 2)
        self.assertEqual(self.product.sellable_stock("S"), 0)
        no_variant = Product.objects.create(
            category=self.product.category, artisan=self.product.artisan,
            name="NoVar", slug="novar-test", price=Decimal("10.00"), stock=7,
        )
        # Товар без вариантов по-прежнему живёт на legacy stock
        self.assertEqual(no_variant.sellable_stock("Standard"), 7)
