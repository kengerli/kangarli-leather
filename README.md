# Kangarli Leather — E-Commerce Marketplace

[![tests](https://github.com/kengerli/kangarli-leather/actions/workflows/tests.yml/badge.svg)](https://github.com/kengerli/kangarli-leather/actions/workflows/tests.yml)

A full-featured e-commerce platform for handcrafted Azerbaijani leather goods, built with Django. Editorial-minimalist storefront, production-grade payment integrity, AI stylist grounded in the live catalog.

**Live demo:** https://kangarli-leather.onrender.com

## Try the demo in 2 minutes

Stripe runs in **sandbox mode** — no real money moves, and the checkout page reminds you of the test card.

1. Browse the catalog, open a product — note the **size guide**, **fitting room** (jackets and hats on the studio model) and **recently viewed** strip.
2. Register (open sign-up) and add something to the cart.
3. Check out with Stripe's test card: **4242 4242 4242 4242**, any future expiry, any CVC.
4. Watch the order appear in your history with delivery-stage tracking, a PDF certificate, and the review form unlock (verified-purchase-only).
5. Ask **Fiko** (Style AI in the nav) for "a gift under 300 AZN" — every product it recommends is resolved against the live database, it cannot invent items or prices.
6. Switch the site to Русский or Azərbaycan in the footer.

---

## Screenshots

| Home & Catalog | Product Detail |
|---|---|
| ![Catalog](docs/screenshots/catalog.png) | ![Product](docs/screenshots/product-detail.png) |

| AI Stylist — Fiko | Our Story |
|---|---|
| ![AI Stylist](docs/screenshots/ai-stylist.png) | ![About](docs/screenshots/about.png) |

---

## Features

- **Product catalog** — categories, artisan profiles, search, filtering, pagination
- **Per-size stock management** — `ProductVariant` model prevents overselling per size
- **Shopping cart** — session-based, stock-capped at add time
- **Stripe Checkout + Webhooks** — stock deduction and order fulfillment happen exclusively in the webhook to prevent double-processing
- **User accounts** — registration, login (with brute-force lockout), order history with delivery stage tracking
- **AI Stylist "Fiko"** — Groq-powered chat, grounded in the live catalog: understands the budget across the conversation, `[ID:n]` tags resolved server-side so it can never invent products or prices, puts together whole looks and shows them on the studio model
- **Fitting room** — jackets and hats on the studio model in any combination, made from the shop's own product photos
- **Virtual Try-On** — pluggable engine (`mock` / LightX / FASHN); off until an API key is set; previews are generated once per product and cached
- **Wishlist** — standalone page + dashboard section
- **Size guide** — per-category modal (belts in cm, EU shoe sizes, hat circumference) driven by the same size definitions that create stock variants
- **Recently viewed** — session-based strip on the product page
- **Favorites & Reviews** — verified-purchase-only reviews
- **i18n** — English / Azerbaijani / Russian, including Russian plural forms
- **Newsletter** subscription
- **Admin panel** — Jazzmin theme with inline variant management
- **Rate limiting** — django-axes + django-ratelimit on login and order endpoints
- **Cloudinary** media storage

---

## Tech Stack

| Layer | Technology |
|---|---|
| Backend | Django 6, Python |
| Database | PostgreSQL (production) / SQLite (local) |
| Payments | Stripe Checkout + Webhooks |
| Media | Cloudinary |
| AI | Groq API (gpt-oss-120b) |
| Auth security | django-axes |
| Static files | WhiteNoise |
| Deployment | Render |
| CI | GitHub Actions — full test suite on every push |
| Monitoring | Sentry (activates via `SENTRY_DSN`) + `/healthz/` probe wired to Render health checks |

---

## Project Structure

```
heritage_project/
├── store/      # Products, categories, artisans, reviews, AI stylist
├── orders/     # Order creation, Stripe payment processing, webhooks
├── cart/       # Session-based shopping cart with variant stock enforcement
├── account/    # Registration, login, dashboard, user settings
└── core/       # Settings, URLs
```

---

## Getting Started

### 1. Clone & set up environment

```bash
git clone https://github.com/kengerli/kangarli-leather.git
cd kangarli-leather/heritage_project
python -m venv venv
venv\Scripts\activate      # Windows
# source venv/bin/activate  # macOS/Linux
pip install -r requirements.txt
```

### 2. Configure environment variables

```bash
cp .env.example .env
```

Edit `.env` with your values:

```env
SECRET_KEY=your-django-secret-key
DEBUG=True

# Leave empty to use SQLite locally
DATABASE_URL=

# Stripe (use test keys for local dev)
STRIPE_PUBLISHABLE_KEY=pk_test_...
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...

# Cloudinary
CLOUDINARY_URL=cloudinary://api_key:api_secret@cloud_name

# Groq AI
GROQ_API_KEY=gsk_...

# Gmail SMTP
EMAIL_HOST_USER=your@gmail.com
EMAIL_HOST_PASSWORD=your-app-password
DEFAULT_FROM_EMAIL=Kangarli Leather <your@gmail.com>
CONTACT_EMAIL=your@gmail.com
```

### 3. Run migrations & create admin

```bash
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

### 4. Forward Stripe webhooks locally

```bash
stripe listen --forward-to localhost:8000/orders/webhook/
```

Copy the `whsec_...` key it prints into your `.env` as `STRIPE_WEBHOOK_SECRET`.

### 5. Run tests

```bash
python manage.py test orders.tests.test_webhook orders.tests.test_views store.tests.test_cart store.tests.test_models store.tests.test_stock_semantics store.tests.test_ai_stylist store.tests.test_storefront core.tests core.test_hardening account.tests --settings=core.settings_test -v 2
```

---

## Key Design Decisions

**Webhook-only fulfillment** — `paid=True` and stock deduction happen exclusively in the Stripe webhook, not in the redirect handler. This prevents double-processing when both fire simultaneously.

**Sold Out ≠ Hidden** — products with zero stock stay visible in the catalog with a "Sold Out" badge. Removing them would break SEO and returning-customer links.

**Stock cap at cart level** — `Cart.add()` enforces the variant stock limit on every add, so users can never place an order for more units than exist. The variant is checked first, with a fallback to the legacy `product.stock` field.

**Verified-purchase reviews** — the review form is only shown to users who have a paid `OrderItem` for that product.

**Grounded AI, not free-text AI** — Fiko's prompt contains only real in-stock products, and it must refer to them as `[ID:n]` tags. The server resolves each tag against the database and rewrites it into the product's actual name and price, so a hallucinated product or wrong price physically cannot reach the customer.

**Try-on generated once, served forever** — each (product, mannequin) preview is rendered by the AI engine a single time and cached on a model row; switching `TRYON_BACKEND` invalidates the cache automatically. A paid engine therefore costs ~one generation per product, not per view.

---

## Architecture & Data Model

The project follows Django's app-per-domain convention. Each app owns its own models, views, URLs, forms, templates and tests, and communicates with the others only through model relationships — there are no cross-app imports of view logic.

| App | Responsibility | Key models |
|---|---|---|
| `store` | Catalog, search, reviews, favorites, AI stylist | `Category`, `Artisan`, `Product`, `ProductVariant`, `Review`, `Favorite`, `Newsletter` |
| `cart` | Session-based shopping cart (no DB model) | — (cart lives in the session via the `Cart` class) |
| `orders` | Checkout, Stripe payment, fulfillment | `Order`, `OrderItem` |
| `account` | Registration, login, dashboard | uses Django's built-in `User` |
| `core` | Project settings, root URLs, shared views | — |

### Entity relationships

- **`Category` → self** (`parent`/`children`) — a self-referencing `ForeignKey` gives a two-level category tree (e.g. *Accessories → Wallets*).
- **`Product` → `Category`** and **`Product` → `Artisan`** — every product belongs to one category and one artisan (`ForeignKey`, `related_name='products'`).
- **`ProductVariant` → `Product`** — one product has many size variants, each with its own stock. `unique_together = ('product', 'size')` prevents duplicate sizes. This is the source of truth for stock; `Product.stock` is kept only as a legacy fallback.
- **`Review` → `Product` / `User`** and **`Favorite` → `Product` / `User`** — `Favorite` uses `unique_together = ('user', 'product')` so a product can't be favorited twice.
- **`Order` → `User`** (`on_delete=SET_NULL`, so deleting a user keeps the order record) and **`OrderItem` → `Order` / `Product`** — `OrderItem` snapshots `price` and `size` at purchase time, so later price or stock changes never alter historical orders.

### Request flow (checkout)

1. User adds a variant to the session cart (`cart.Cart.add`, stock-capped).
2. Checkout creates an unpaid `Order` + `OrderItem`s and redirects to **Stripe Checkout**.
3. Stripe calls the **webhook** (`orders/webhook/`), which is the *only* place that sets `paid=True` and deducts `ProductVariant.stock` — preventing double-processing if the redirect and webhook race.
4. A confirmation email is sent and the order appears in the user's history with delivery-stage tracking.

### Design choices

- **ORM efficiency** — list and detail views use `select_related('category', 'artisan')` and `prefetch_related` to avoid N+1 queries; `Category` and `Product` carry DB indexes on frequently filtered fields.
- **Security** — `django-axes` locks out brute-force login attempts, `django-ratelimit` throttles login and order endpoints, secrets are read from environment variables, and `DEBUG=False` in production.
- **Stateless cart** — keeping the cart in the session (not the DB) keeps anonymous browsing fast and avoids orphaned cart rows.

---

## Author

**Fikret Kangarli** — [GitHub](https://github.com/kengerli) · [LinkedIn](https://linkedin.com/in/your-profile)
