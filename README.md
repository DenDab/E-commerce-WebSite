# Django E-Commerce Shop

A full-stack e-commerce web application built with Django and SQLite.

## Features

- **Product catalog**: parent categories and subcategories, product pages with photo galleries and related products
- **Filtering and sorting**: filter by subcategory, sort by price, color, or size (sort values are whitelisted)
- **User authentication**: registration, login, and logout using Django's auth system
- **Shopping cart**: session-based cart with quantity limits based on stock
- **Online payments**: checkout through [Stripe Checkout](https://stripe.com/payments/checkout), a ready-made hosted payment page. A signed webhook marks orders as paid and updates stock.
- **Admin panel**: manage categories, products, galleries, and orders (Jazzmin theme)
- **Contact form**: messages are saved to the database and listed in the admin
- **Automated tests**: 13 unit, integration and regression tests written with Django's `TestCase`; Stripe API calls are mocked

## Tech stack

Python, Django 5.2, SQLite (Django ORM), Bootstrap, Stripe

## Getting started

```bash
python -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate
pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

## Payments setup (Stripe test mode)

1. Create a free Stripe account and copy the **test** secret key.
2. Copy `.env.example` to `.env` and fill in the keys (`.env` is git-ignored and loaded automatically):

```bash
STRIPE_SECRET_KEY=sk_test_...
STRIPE_WEBHOOK_SECRET=whsec_...
SITE_URL=http://127.0.0.1:8000
```

3. Forward webhooks to your local server with the [Stripe CLI](https://stripe.com/docs/stripe-cli):

```bash
stripe listen --forward-to localhost:8000/stripe/webhook/
```

The CLI prints the `whsec_...` signing secret. Use the test card `4242 4242 4242 4242` with any future expiry date and any CVC.

## Running tests

```bash
python manage.py test                        # whole suite
python manage.py test -v 2                   # list every test
```

Tests run against a temporary database and never call the real Stripe API.

| Type | What it covers |
|---|---|
| unit | `Cart` stock limits, totals and removal; order totals keep the price at time of order |
| integration | category listing and sort whitelist, open-redirect protection on login, contact form, Stripe checkout, webhook signature check and idempotent stock updates |
| regression | fixed bugs: category button without a link, broken product gallery, orders created when Stripe is not configured |

## Project structure

```
conf/               project settings and root URLs
shop/models.py      Category, Product, Gallery, Order, OrderItem
shop/views.py       catalog, auth, cart, checkout, Stripe webhook
shop/cart.py        session-based cart
shop/tests.py       unit, integration and regression tests
templates/          base layout and shared components
```
