"""
Тесты граундинга AI-стилиста (ai_stylist_api).

Groq полностью мокируется — проверяется серверная часть контракта:
модель обязана ссылаться на товары только тегами [ID:n]; сервер
резолвит каждый тег против БД и физически не может показать клиенту
выдуманный товар, чужую цену или распроданную позицию.
"""
from decimal import Decimal
from unittest.mock import MagicMock, patch

import groq
import httpx
from django.contrib.auth import get_user_model
from django.contrib.staticfiles import finders
from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from store import showcase, stylist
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
        with patch('store.stylist.groq.Groq', return_value=mock_groq_reply(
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
        self.assertIn(f"/product/{product.id}/", card['url'])

    def test_unknown_id_tag_is_stripped(self):
        """Выдуманный моделью ID не доходит до клиента ни текстом, ни карточкой."""
        make_product("Real Belt", "real-belt", "90.00", stock=2)
        with patch('store.stylist.groq.Groq', return_value=mock_groq_reply(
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
        with patch('store.stylist.groq.Groq', return_value=mock_groq_reply(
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
        with patch('store.stylist.groq.Groq', return_value=mock_groq_reply(
                f"Within budget: [ID:{cheap.id}].")) as groq_cls:
            response = self.ask("gift under 300")

        self.assertEqual(response.status_code, 200)
        system_prompt = (groq_cls.return_value.chat.completions.create
                         .call_args.kwargs['messages'][0]['content'])
        self.assertIn("Modest Wallet", system_prompt)
        self.assertNotIn("Grand Jacket", system_prompt)

    def test_whole_catalog_reaches_the_model_in_any_language(self):
        """Поиск по английским словам прятал товары от русских и азербайджанских запросов."""
        make_product("Topeka Belt", "topeka-belt", "150.00", stock=4)
        for n in range(25):
            make_product(f"Boot {n}", f"boot-{n}", "750.00", stock=4)
        with patch('store.stylist.groq.Groq', return_value=mock_groq_reply("Да.")) as groq_cls:
            self.ask("нужен ремень")
        self.assertIn("Topeka Belt", self.prompt(groq_cls))

    def test_budget_is_remembered_from_earlier_turns(self):
        make_product("Modest Wallet", "modest-wallet", "150.00", stock=4)
        make_product("Grand Jacket", "grand-jacket", "900.00", stock=4)
        with patch('store.stylist.groq.Groq', return_value=mock_groq_reply("Ok.")) as groq_cls:
            self.client.post(self.url, content_type='application/json', data={
                'message': 'а в коричневом?',
                'history': [{'role': 'user', 'content': 'подарок до 300 манат'},
                            {'role': 'assistant', 'content': 'Вот кошелёк (900 AZN).'}],
            })
        self.assertNotIn("Grand Jacket", self.prompt(groq_cls))

    def test_retired_model_falls_back_to_the_next_one(self):
        client = mock_groq_reply("Hello.")
        gone = groq.NotFoundError('gone', response=httpx.Response(404, request=httpx.Request('POST', 'http://x')), body=None)
        client.chat.completions.create.side_effect = [gone, client.chat.completions.create.return_value]
        with self.settings(GROQ_MODEL='retired'), patch('store.stylist.groq.Groq', return_value=client):
            response = self.ask()
        self.assertEqual(response.json()['reply'], "Hello.")
        self.assertEqual(client.chat.completions.create.call_args.kwargs['model'], stylist.FALLBACK_MODELS[0])

    def test_busy_service_says_so(self):
        client = MagicMock()
        client.chat.completions.create.side_effect = groq.RateLimitError(
            'slow', response=httpx.Response(429, request=httpx.Request('POST', 'http://x')), body=None)
        with patch('store.stylist.groq.Groq', return_value=client):
            self.assertEqual(self.ask().status_code, 429)

    def test_recommended_jacket_and_hat_come_as_a_look(self):
        jacket = make_product("Suede jacket", "suede", "650.00", stock=2)
        hat = make_product("Yukon hat", "yukon", "240.00", stock=2)
        Product.objects.filter(id=jacket.id).update(image='p/jacket3_ow7ppq.jpg')
        Product.objects.filter(id=hat.id).update(image='p/hat1_xccspa.jpg')
        with patch('store.stylist.groq.Groq', return_value=mock_groq_reply(f"[ID:{hat.id}] with [ID: {jacket.id}].")):
            look = self.ask().json()['look']
        self.assertIn('jacket3_ow7ppq', look['jacket'])
        self.assertIn('hat1_xccspa', look['hat'])
        self.assertEqual(look['url'], f"{reverse('store:fitting_room')}?jacket={jacket.id}&hat={hat.id}")

    def prompt(self, groq_cls):
        return groq_cls.return_value.chat.completions.create.call_args.kwargs['messages'][0]['content']


class BudgetTests(SimpleTestCase):
    def test_reads_money_and_nothing_else(self):
        for text, budget in {
            'gift under 300': 300, 'до 500': 500, '300azn': 300, 'up to 1,500 AZN': 1500,
            'бюджет 1 200 манат': 1200, '200-400 azn': 400, 'не дороже 250': 250, '300 AZN-dək': 300,
            '2 тыс манат': 2000, '450': 450, 'büdcəm 400': 400,
            'ремень на 95 см': None, 'belt size 100': None, 'something from the 1980s': None,
            'от 500 манат': None, 'более 40 лет, 42 размер': None, 'up to 95 cm': None, 'under $300': None,
            'боты до 10 лет службы': None, '': None,
        }.items():
            with self.subTest(text):
                self.assertEqual(stylist.find_budget(text), budget)


class FittingRoomTests(TestCase):
    def setUp(self):
        self.jacket = make_product("Suede jacket", "suede", "650.00", stock=0)
        self.hat = make_product("Yukon hat", "yukon", "240.00", stock=2)
        Product.objects.filter(id=self.jacket.id).update(image='p/jacket3_ow7ppq.jpg')
        Product.objects.filter(id=self.hat.id).update(image='p/hat1_xccspa.jpg')
        self.url = reverse('store:fitting_room')

    def test_shows_the_chosen_pieces_even_when_sold_out(self):
        page = self.client.get(self.url, {'jacket': self.jacket.id, 'hat': self.hat.id})
        self.assertContains(page, 'src="/static/store/fit/jacket3_ow7ppq.webp"')
        self.assertContains(page, 'src="/static/store/fit/hat1_xccspa.webp"')

    def test_survives_nonsense_and_an_empty_shop(self):
        self.assertEqual(self.client.get(self.url, {'jacket': 'x', 'hat': '-1'}).status_code, 200)
        Product.objects.all().delete()
        self.assertEqual(self.client.get(self.url).status_code, 200)

    def test_every_listed_picture_exists(self):
        for names in showcase.FITTED.values():
            for name in names:
                self.assertIsNotNone(finders.find(f'store/fit/{name}.webp'), name)
