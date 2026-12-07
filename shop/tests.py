"""Unit, integration and regression tests for the shop. Stripe API calls are mocked."""
import json
from unittest.mock import patch, MagicMock

import stripe
from django.contrib.auth.models import User
from django.contrib.sessions.backends.db import SessionStore
from django.test import RequestFactory, TestCase, override_settings
from django.urls import reverse

from .cart import Cart
from .models import Category, Product, Gallery, Order, OrderItem, ContactMessage

PASSWORD = 'S3cure-pass-987'


def make_catalog():
    """A parent category with one subcategory holding two products (stock 5 and 2)."""
    parent = Category.objects.create(title='Rings', slug='rings')
    sub = Category.objects.create(title='Silver rings', slug='silver-rings', parent=parent)
    cheap = Product.objects.create(title='Cheap ring', slug='cheap-ring', price=10, quantity=5, category=sub)
    pricey = Product.objects.create(title='Pricey ring', slug='pricey-ring', price=99.5, quantity=2, category=sub)
    return parent, cheap, pricey


# ---------- unit tests ----------

class CartUnitTests(TestCase):
    """The Cart class on its own, without going through HTTP."""

    def setUp(self):
        _, self.cheap, self.pricey = make_catalog()
        request = RequestFactory().get('/')
        request.session = SessionStore()
        self.cart = Cart(request)

    def test_quantity_is_capped_by_stock(self):
        self.assertEqual(self.cart.add(self.pricey, 10), 2)
        self.cheap.quantity = 0
        self.assertEqual(self.cart.add(self.cheap, 1), 0)
        self.assertEqual(len(self.cart), 2)

    def test_total_update_and_remove(self):
        self.cart.add(self.cheap, 3)
        self.cart.add(self.pricey, 1)
        self.assertEqual(self.cart.get_total(), 129.5)
        self.cart.set_quantity(self.cheap, 0)
        self.assertEqual([item['product'] for item in self.cart.items()], [self.pricey])


class OrderUnitTests(TestCase):
    def test_total_uses_price_at_time_of_order(self):
        _, cheap, pricey = make_catalog()
        order = Order.objects.create(user=User.objects.create_user('buyer', password=PASSWORD))
        OrderItem.objects.create(order=order, product=cheap, price=10, quantity=3)
        OrderItem.objects.create(order=order, product=pricey, price=99.5, quantity=1)
        Product.objects.update(price=1000)  # later price changes must not affect the order
        self.assertEqual(order.get_total(), 129.5)


# ---------- integration tests ----------

class CatalogTests(TestCase):
    def setUp(self):
        self.parent, self.cheap, self.pricey = make_catalog()
        self.url = reverse('category_detail', args=['rings'])

    def test_category_page_lists_its_own_and_subcategory_products_only(self):
        direct = Product.objects.create(title='Direct', slug='direct', price=1, category=self.parent)
        other = Product.objects.create(title='Bag', slug='bag', price=5,
                                       category=Category.objects.create(title='Bags', slug='bags'))
        products = set(self.client.get(self.url).context['products'])
        self.assertEqual(products, {self.cheap, self.pricey, direct})
        self.assertNotIn(other, products)

    def test_sorting_and_whitelist(self):
        desc = list(self.client.get(self.url, {'sort': '-price'}).context['products'])
        self.assertEqual(desc, [self.pricey, self.cheap])
        self.assertEqual(self.client.get(self.url, {'sort': 'password'}).status_code, 200)


class AuthAndContactTests(TestCase):
    def test_login_does_not_redirect_to_external_sites(self):
        User.objects.create_user('buyer', password=PASSWORD)
        response = self.client.post(reverse('login'), {
            'username': 'buyer', 'password': PASSWORD, 'next': 'https://evil.example.com/'})
        self.assertRedirects(response, reverse('index'))
        self.assertIn('_auth_user_id', self.client.session)

    def test_contact_form_saves_valid_messages_only(self):
        self.client.post(reverse('contact'), {'email': 'not-an-email'})
        self.assertFalse(ContactMessage.objects.exists())
        response = self.client.post(reverse('contact'), {
            'name': 'Ann', 'email': 'ann@example.com', 'subject': 'Order', 'message': 'Hello'})
        self.assertRedirects(response, reverse('contact'))
        self.assertEqual(ContactMessage.objects.count(), 1)


@override_settings(STRIPE_SECRET_KEY='sk_test_dummy', STRIPE_WEBHOOK_SECRET='whsec_dummy',
                   SITE_URL='http://testserver')
class PaymentTests(TestCase):
    def setUp(self):
        _, self.cheap, self.pricey = make_catalog()
        self.user = User.objects.create_user('buyer', password=PASSWORD)

    @patch('shop.views.stripe.checkout.Session.create')
    def test_checkout_creates_order_and_redirects_to_stripe(self, create):
        create.return_value = MagicMock(id='cs_test_123', url='https://checkout.stripe.com/pay/cs_test_123')
        self.client.force_login(self.user)
        self.client.post(reverse('cart_add', args=['cheap-ring']), {'quantity': 2})
        self.client.post(reverse('cart_add', args=['pricey-ring']), {'quantity': 1})

        response = self.client.post(reverse('checkout'))

        self.assertRedirects(response, 'https://checkout.stripe.com/pay/cs_test_123',
                             fetch_redirect_response=False)
        order = Order.objects.get()
        self.assertEqual((order.status, order.stripe_session_id), (Order.Status.PENDING, 'cs_test_123'))
        self.assertEqual(order.get_total(), 119.5)
        amounts = sorted(i['price_data']['unit_amount'] * i['quantity']
                         for i in create.call_args.kwargs['line_items'])
        self.assertEqual(amounts, [2000, 9950])  # cents

    def _webhook(self, order):
        event = {'type': 'checkout.session.completed',
                 'data': {'object': {'client_reference_id': str(order.pk)}}}
        return self.client.post(reverse('stripe_webhook'), data=json.dumps(event),
                                content_type='application/json', HTTP_STRIPE_SIGNATURE='sig')

    def _pending_order(self):
        order = Order.objects.create(user=self.user)
        OrderItem.objects.create(order=order, product=self.cheap, price=10, quantity=2)
        return order

    def test_webhook_with_invalid_signature_is_rejected(self):
        order = self._pending_order()
        self.assertEqual(self._webhook(order).status_code, 400)  # real signature check runs
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PENDING)

    @patch('shop.views.stripe.Webhook.construct_event')
    def test_paid_webhook_marks_order_paid_and_reduces_stock_once(self, construct):
        order = self._pending_order()
        construct.side_effect = lambda *args: json.loads(args[0])
        self._webhook(order)
        self._webhook(order)  # Stripe may deliver the same event twice
        order.refresh_from_db()
        self.cheap.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertEqual(self.cheap.quantity, 3)


# ---------- regression tests ----------

class RegressionTests(TestCase):
    """Each test covers a bug that was found and fixed, so it cannot come back unnoticed."""

    def setUp(self):
        _, self.cheap, _ = make_catalog()

    def test_go_shop_button_links_to_category(self):
        """Bug: the "Go Shop" button on the home page had no href, so clicking it did nothing."""
        response = self.client.get(reverse('index'))
        self.assertContains(response, '<a href="/category/rings/" class="btn btn-success">Go Shop</a>', html=True)

    def test_product_gallery_shows_each_photo_once(self):
        """Bug: the main photo had a hardcoded broken path and every thumbnail was repeated three times."""
        Gallery.objects.create(product=self.cheap, image='products/front.jpg')
        Gallery.objects.create(product=self.cheap, image='products/back.jpg')
        response = self.client.get(self.cheap.get_absolute_url())
        self.assertNotContains(response, 'assets/img/product_single_10.jpg')
        self.assertContains(response, 'src="/media/products/front.jpg"', count=2)  # main photo + thumbnail
        self.assertContains(response, 'src="/media/products/back.jpg"', count=1)   # thumbnail only

    @override_settings(STRIPE_SECRET_KEY='')
    @patch('shop.views.stripe.checkout.Session.create')
    def test_checkout_without_stripe_key_does_not_create_order(self, create):
        """Bug: with no Stripe key, every payment attempt left a cancelled order in the database."""
        create.side_effect = stripe.AuthenticationError('No API key provided')
        self.client.force_login(User.objects.create_user('buyer', password=PASSWORD))
        self.client.post(reverse('cart_add', args=['cheap-ring']), {'quantity': 1})
        with self.assertLogs('shop.views', level='ERROR'):
            response = self.client.post(reverse('checkout'))
        self.assertRedirects(response, reverse('cart_detail'))
        self.assertFalse(Order.objects.exists())
