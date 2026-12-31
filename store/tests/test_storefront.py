"""Homepage, catalog address, product page and the prepared imagery."""
import importlib
import json

from django.apps import apps
from django.test import SimpleTestCase, TestCase
from django.urls import reverse

from store import showcase
from store.models import Artisan, Category, Product, ProductVariant
from store.templatetags.media_tags import photo

copy_migration = importlib.import_module('store.migrations.0020_shorter_catalog_copy')
COPY = json.loads(copy_migration.COPY.read_text(encoding='utf-8'))


class CatalogMixin:
    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name='Test Belts', slug='test-belts')
        cls.artisan = Artisan.objects.create(name='Test Maker', region='Baku', description='d')

    def make(self, slug, stock=2, sizes=('Standard',), **kwargs):
        product = Product.objects.create(
            name=kwargs.pop('name', slug), slug=slug, description=kwargs.pop('description', 'd'),
            price=100, category=self.category, artisan=self.artisan, is_available=True, **kwargs)
        for size in sizes:
            ProductVariant.objects.update_or_create(
                product=product, size=size, defaults={'stock': stock})
        return product


class StorefrontTests(CatalogMixin, TestCase):
    def test_home_renders_with_an_empty_catalog(self):
        Product.objects.all().delete()
        self.assertEqual(self.client.get(reverse('store:home')).status_code, 200)

    def test_home_lead_piece_links_to_the_product(self):
        lead = self.make(showcase.HOME_LEAD)
        lead.image.name = 'products/2026/05/31/jacket9_a1myp0'
        lead.save()
        self.assertContains(self.client.get('/'), lead.get_absolute_url())

    def test_old_catalog_links_reach_the_shop(self):
        for query in ('q=belt', 'sort_by=price_asc', 'min_price=10', 'page=2'):
            response = self.client.get(f'/?{query}')
            self.assertRedirects(response, f"{reverse('store:product_list')}?{query}", status_code=301)

    def test_sold_out_pieces_stay_in_the_shop(self):
        self.make('gone', stock=0, name='Gone belt')
        response = self.client.get(reverse('store:product_list'))
        self.assertContains(response, 'Gone belt')
        self.assertContains(response, 'Sold Out')

    def test_product_page_form_adds_to_the_cart(self):
        product = self.make('plain')
        page = self.client.get(product.get_absolute_url())
        self.assertContains(page, 'name="size"')
        size = page.context['cart_product_form'].fields['size'].choices[0][0]
        self.client.post(reverse('cart:cart_add', args=[product.id]),
                         {'size': size, 'quantity': 1, 'override': False})
        self.assertContains(self.client.get(reverse('cart:cart_detail')), 'plain')

    def test_review_form_is_for_verified_buyers_only(self):
        page = self.client.get(self.make('reviewed').get_absolute_url())
        self.assertNotContains(page, 'id="review-form"')


class CatalogCopyTests(CatalogMixin, TestCase):
    slug = 'genuine-caiman-belt'

    def test_original_text_is_replaced_and_restored(self):
        text = COPY[self.slug]
        # the admin saves line breaks as \r\n
        product = self.make(self.slug, name=text['old_name'],
                            description=text['old_description'].replace('\n', '\r\n'))
        copy_migration.forwards(apps, None)
        product.refresh_from_db()
        self.assertEqual((product.name, product.description), (text['name'], text['description']))
        copy_migration.backwards(apps, None)
        product.refresh_from_db()
        self.assertEqual(product.name, text['old_name'])

    def test_text_edited_by_the_owner_is_left_alone(self):
        product = self.make(self.slug, name=COPY[self.slug]['old_name'], description='My own words')
        copy_migration.forwards(apps, None)
        product.refresh_from_db()
        self.assertEqual(product.description, 'My own words')


class ImageryTests(SimpleTestCase):
    def test_cloudinary_photos_are_resized_and_local_ones_untouched(self):
        url = 'https://res.cloudinary.com/demo/image/upload/v1/media/a'
        self.assertEqual(
            photo(url, 700),
            'https://res.cloudinary.com/demo/image/upload/f_auto,q_auto,c_limit,w_700/v1/media/a')
        self.assertEqual(photo('/media/a.jpg', 700), '/media/a.jpg')

    def test_a_replaced_cover_drops_its_cutout(self):
        product = Product()
        product.image.name = 'products/2026/05/31/jacket9_a1myp0'
        self.assertIn('cut/jacket9_a1myp0.webp', showcase.cutout_url(product))
        product.image.name = 'products/2027/01/02/new_photo'
        self.assertEqual(showcase.cutout_url(product), '')


class AccountPagesTests(TestCase):
    def test_pages_render_signed_in_and_unpaid_order_has_no_certificate(self):
        from django.contrib.auth.models import User
        from orders.models import Order

        user = User.objects.create_user("buyer", "b@example.com", "pass12345")
        order = Order.objects.create(
            user=user, first_name="B", last_name="B", email="b@example.com",
            address="28 May Street 12", city="Baku",
        )
        self.client.force_login(user)
        for name in ("account:dashboard", "account:settings", "orders:user_orders", "store:wishlist", "cart:cart_detail"):
            self.assertEqual(self.client.get(reverse(name)).status_code, 200, name)
        page = self.client.get(reverse("orders:user_orders"))
        self.assertNotContains(page, reverse("orders:order_certificate", args=[order.id]))


class StaticPhotoFormatTests(SimpleTestCase):
    """A WebP or AVIF file named .jpg is served with the wrong type and may not show in Safari."""

    def test_extension_matches_content(self):
        from pathlib import Path

        from django.conf import settings
        from PIL import Image

        formats = {".jpg": "JPEG", ".jpeg": "JPEG", ".png": "PNG", ".webp": "WEBP"}
        for path in (Path(settings.BASE_DIR) / "store" / "static").rglob("*"):
            if path.suffix.lower() in formats:
                with Image.open(path) as image:
                    self.assertEqual(image.format, formats[path.suffix.lower()], path.name)


class AddWithoutReloadTests(TestCase):
    def setUp(self):
        category = Category.objects.create(name="Belts", slug="belts")
        artisan = Artisan.objects.create(name="Ali", slug="ali", region="Baku")
        self.product = Product.objects.create(
            category=category, artisan=artisan, name="Belt", slug="belt", price=100, size_type="belts",
        )
        ProductVariant.objects.update_or_create(product=self.product, size="90", defaults={"stock": 2})

    def add(self, **extra):
        return self.client.post(
            reverse("cart:cart_add", args=[self.product.id]),
            {"size": "90", "quantity": 1, "override": "False"}, **extra,
        )

    def test_answers_json_and_keeps_the_stock_cap(self):
        ajax = {"HTTP_X_REQUESTED_WITH": "XMLHttpRequest"}
        self.assertEqual(self.add(**ajax).json(), {"added": True, "note": "", "count": 1})
        self.add(**ajax)
        third = self.add(**ajax).json()
        self.assertFalse(third["added"])
        self.assertTrue(third["note"])
        self.assertEqual(third["count"], 2)

    def test_plain_form_post_still_redirects(self):
        self.assertEqual(self.add().status_code, 302)
