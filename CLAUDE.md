# CLAUDE.md

Context for Claude Code working in this repository. Read this before making changes.

## Project

**Kangarli Leather** — a full-featured Django e-commerce site for handcrafted Azerbaijani leather goods (belts, bags, hats, jackets, boots, wallets), built as a portfolio piece. Deployed at https://kangarli-leather.onrender.com. Stripe runs in **test/sandbox mode** — no real money moves — but the site should still be engineered to production-grade standards, since demonstrating that is the point of the portfolio.

## Stack

- Django 6 / Python. SQLite locally, PostgreSQL in production (`DATABASE_URL`).
- Bootstrap 5 + vanilla JS, loaded via CDN — **no Node/npm, no bundler, no build step**.
- Fonts: Playfair Display (serif, headings) + Inter (sans, body) via Google Fonts CDN.
- Stripe Checkout + Webhooks for payment.
- Cloudinary for media storage.
- Groq API (`openai/gpt-oss-120b`) powers the "Fiko" AI stylist.
- django-axes + django-ratelimit for auth/brute-force security.
- WhiteNoise for static files. Deployed on Render (`render.yaml`, `build.sh`).
- i18n: English / Azerbaijani / Russian (`locale/az`, `locale/ru`) — new user-facing strings need `{% trans %}` and adding to all three `.po` files.

## App map

| App | Owns | Notes |
|---|---|---|
| `store/` | Catalog, categories, artisans, reviews, favorites, AI stylist, virtual try-on | Biggest app. `views.py` ~560 lines, `models.py` ~380 lines |
| `cart/` | Session-based cart | No DB model — cart lives in the session via the `Cart` class in `cart/cart.py` |
| `orders/` | Checkout, Stripe payment, webhook fulfillment, invoices/emails | `certificate.py` generates PDF invoices via reportlab |
| `account/` | Registration, login (with lockout), dashboard, order history | Uses Django's built-in `User` |
| `core/` | Settings, root urls, shared views | `settings_test.py` extends `settings.py` for the test run |

Apps talk to each other only through model relationships — no cross-app view imports. Keep it that way.

## Commands

```bash
python manage.py runserver
python manage.py migrate
python manage.py createsuperuser
python manage.py test orders.tests.test_webhook orders.tests.test_views store.tests.test_cart store.tests.test_models store.tests.test_stock_semantics store.tests.test_ai_stylist store.tests.test_storefront core.tests core.test_hardening account.tests --settings=core.settings_test -v 2
stripe listen --forward-to localhost:8000/orders/webhook/   # forward Stripe webhooks locally
```

## Rules that are not up for reinterpretation

No real money is on the line (Stripe is in test mode), but these patterns are the whole point of the portfolio — they're what makes this look like production-grade e-commerce engineering rather than a toy project. Move fast on everything else, but these five hold regardless of how much the codebase changes shape:

1. **Webhook-only fulfillment.** `Order.paid` is set to `True` and `ProductVariant.stock` is deducted *only* inside `orders/webhooks.py` (`stripe_webhook`). Never do either in the checkout redirect/success view — that path racing the webhook is exactly what this design avoids (see `orders/views.py` docstring at the `payment_done` view).
2. **`ProductVariant.stock` is the source of truth**, not the legacy `Product.stock` field. `cart.Cart.add()` enforces the variant stock cap on every add — any new add-to-cart path must do the same.
3. **Never hide sold-out products.** Zero-stock items stay in the catalog with a "Sold Out" badge. Filtering them out breaks SEO and bookmarked/shared links.
4. **`OrderItem` snapshots `price` and `size` at purchase time.** Never refactor it to read live `Product`/`ProductVariant` data — historical orders must not change when catalog prices change later.
5. **Reviews are verified-purchase-only** — the review form only renders for users with a paid `OrderItem` for that product. Don't loosen this without being asked.

Run the test command above after touching anything in `orders/`, `cart/`, or `store/models.py`. If it's not green, the change isn't done.

## Current frontend

Server-rendered Django templates + Bootstrap 5 grid/components. `store/static/store/css/atelier.css` (loaded last) holds the "dark atelier" look used on every page: near-black, large leather close-ups, Playfair 400, few words, no boxes or glow. Pages set `{% block main_class %}`: `site-full` (dark) or `site-full paper page` (bag, checkout, account, contact). `main.css` still carries the older markup of the care guide.

- `/` is the editorial homepage (`store:home`), `/shop/` is the catalog (`store:product_list`). Old `/?q=…` links redirect.
- `store/showcase.py` lists hand-made cut-outs and close-ups, keyed by the cover photo's file name, and the pieces with a fixed place on the homepage.
- Print product photos with `{{ image.url|photo:700 }}` (`media_tags`), so Cloudinary serves a resized version instead of a multi-megabyte original.
- Motion lives in `store/js/motion.js` and the last section of `atelier.css`. One idea, light on leather: a WebGL lamp over the homepage close-up, photos in `.frame` coming out of the dark on scroll, pages dissolving. No wipes, flying tiles or bounces: the owner found those cheap. All of it is off under "reduce motion". Add to bag works without a reload.
- Category names are translated with `{% trans c.name %}`: a new category needs its name in the `.po` files.

No JS framework. Any new animation/interaction library (GSAP, AOS, etc.) should be CDN-loaded to match the existing pattern — don't introduce a Node build step unless it's explicitly agreed first, since Render's deploy (`build.sh`) has no Node stage today.

## Features already in the codebase worth knowing about before "adding" them again

- **Favorites** (`store.Favorite`) already function as a wishlist — shown as a section in the account dashboard (`account/templates/account/dashboard.html#wishlist-section`), not yet a standalone page.
- **Fitting room** (`store:fitting_room`, `store/static/store/fit/`, `FITTED` in `store/showcase.py`): our own product photos composed on the studio mannequin, no AI. Jackets are whole pictures, hats are transparent layers over the top half of the same 4:5 frame. Product pages of these pieces link to it, Fiko shows looks with it. A new jacket or hat needs a picture prepared by hand.
- **AI try-on** (`store/tryon.py`, `store/TRYON_SETUP.md`, models `TryOnRequest` / `MannequinTryOn`): pluggable backend via `TRYON_BACKEND=fashn|lightx`, no API key configured. The product page offers it only when a real engine is set, and only for jackets without a fitting-room picture.
- **AI Stylist "Fiko"** (`store/stylist.py`, view `ai_stylist_api`, `store/js/fiko.js`): the prompt carries every in-stock piece within the budget named anywhere in the conversation; the model answers with `[ID:n]` tags that are resolved against the DB, so it cannot invent products or prices. Groq retires models: `FALLBACK_MODELS` takes over, so keep that list current (https://console.groq.com/docs/deprecations).
- **Stock alerts** (`store.StockAlert`) — back-in-stock email subscription, already wired.
- **Sizes** (`store/sizes.py`) — per-category size logic (belts in cm, footwear/hats in their own scales).

## Environment

Copy `.env.example` to `.env`. Never hardcode or commit secrets (Stripe keys, Groq key, Cloudinary URL, email credentials) — they're all read from environment variables in `core/settings.py`.
