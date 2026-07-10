"""
Тесты граундинга AI-стилиста (ai_stylist_api).

Groq полностью мокируется — проверяется серверная часть контракта:
модель обязана ссылаться на товары только тегами [ID:n]; сервер
резолвит каждый тег против БД и физически не может показать клиенту
выдуманный товар, чужую цену или распроданную позицию.
"""
from decimal import Decimal
from unittest.mock import MagicMock, patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse

from store.models import Artisan, Category, Product, ProductVariant

User = get_user_model()


def make_product(name, slug, price, stock, description="Premium leather."):
    artisan = Artisan.objects.create(name=f"Artisan {slug}", region="Baku", description="x")
    category = Category.objects.create(name=f"Cat {slug}", slug=f"cat-{slug}")
    product = Product.objects.create(
        category=category, artisan=artisan,
        name=name, slug=slug,
        price=Decimal(price), description=description,
    )
    ProductVariant.objects.create(product=product, size="Standard", stock=stock)
    return product


def mock_groq_reply(text):
    """Groq-клиент, чей chat.completions.create вернёт заданный текст."""
    client = MagicMock()
    completion = MagicMock()
    completion.choices = [MagicMock(message=MagicMock(content=text))]
    client.chat.completions.create.return_value = completion
    return client


@override_settings(GROQ_API_KEY='test-key')
class AiStylistGroundingTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='buyer', password='x')
        self.client.force_login(self.user)
        self.url = reverse('store:stylist_api')

    def ask(self, message="a belt for work"):
        return self.client.post(
            self.url,
            data={'message': message, 'history': []},
            content_type='application/json',
        )

    # ── контракт эндпоинта ────────────────────────────────────────────────

    def test_requires_login(self):
        self.client.logout()
        response = self.ask()
        self.assertEqual(response.status_code, 302)  # redirect to login

    def test_empty_message_is_rejected(self):
        response = self.ask(message="   ")
        self.assertEqual(response.status_code, 400)

    @override_settings(GROQ_API_KEY='')
    def test_missing_api_key_returns_503(self):
        response = self.ask()
        self.assertEqual(response.status_code, 503)

    # ── граундинг ─────────────────────────────────────────────────────────

    def test_id_tag_is_resolved_to_db_name_and_price(self):
        """Тег [ID:n] заменяется настоящими именем и ценой из БД."""
        product = make_product("Bison Work Belt", "bison-belt", "120.00", stock=3)
        with patch('store.views.Groq', return_value=mock_groq_reply(
                f"For work I would choose [ID:{product.id}] — it ages well.")):
            response = self.ask("a belt for work")

        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data['success'])
        # имя и цена в тексте — из БД, не от модели
        self.assertIn("Bison Work Belt", data['reply'])
        self.assertIn("120", data['reply'])
        self.assertNotIn("[ID:", data['reply'])
        # карточка содержит серверные данные
        self.assertEqual(len(data['products']), 1)
        card = data['products'][0]
        self.assertEqual(card['id'], product.id)
        self.assertEqual(card['name'], "Bison Work Belt")
        self.assertEqual(card['price'], "120.00")
        self.assertEqual(card['size_type'], 'belt')
        self.assertIn(f"/product/{product.id}/", card['url'])

    def test_unknown_id_tag_is_stripped(self):
        """Выдуманный моделью ID не доходит до клиента ни текстом, ни карточкой."""
        make_product("Real Belt", "real-belt", "90.00", stock=2)
        with patch('store.views.Groq', return_value=mock_groq_reply(
                "You should buy [ID:999999], a wonderful invention.")):
            response = self.ask("belt")

        data = response.json()
        self.assertTrue(data['success'])
        self.assertNotIn("[ID:", data['reply'])
        self.assertNotIn("999999", data['reply'])
        self.assertEqual(data['products'], [])

    def test_sold_out_product_cannot_be_recommended(self):
        """Товар с нулевым стоком не попадает ни в промпт, ни в ответ,
        даже если модель вернёт его ID."""
        sold_out = make_product("Sold Out Hat", "gone-hat", "200.00", stock=0)
        with patch('store.views.Groq', return_value=mock_groq_reply(
                f"Try [ID:{sold_out.id}].")) as groq_cls:
            response = self.ask("hat")

        data = response.json()
        self.assertTrue(data['success'])
        self.assertEqual(data['products'], [])
        self.assertNotIn("Sold Out Hat", data['reply'])
        # и в каталог системного промпта он тоже не попал
        system_prompt = (groq_cls.return_value.chat.completions.create
                         .call_args.kwargs['messages'][0]['content'])
        self.assertNotIn("Sold Out Hat", system_prompt)

    def test_budget_scopes_the_prompt_catalog(self):
        """При названном бюджете дорогие товары не показываются модели вовсе."""
        cheap = make_product("Modest Wallet", "modest-wallet", "150.00", stock=4)
        make_product("Grand Jacket", "grand-jacket", "900.00", stock=4)
        with patch('store.views.Groq', return_value=mock_groq_reply(
                f"Within budget: [ID:{cheap.id}].")) as groq_cls:
            response = self.ask("gift under 300")

        self.assertEqual(response.status_code, 200)
        system_prompt = (groq_cls.return_value.chat.completions.create
                         .call_args.kwargs['messages'][0]['content'])
        self.assertIn("Modest Wallet", system_prompt)
        self.assertNotIn("Grand Jacket", system_prompt)
