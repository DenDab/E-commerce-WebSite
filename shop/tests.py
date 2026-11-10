import json
from unittest.mock import patch, MagicMock

import stripe
from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from .cart import Cart
from .models import Category, Product, Order, OrderItem


def make_catalog():
    parent = Category.objects.create(title='Rings', slug='rings')
    sub = Category.objects.create(title='Silver rings', slug='silver-rings', parent=parent)
    cheap = Product.objects.create(title='Cheap ring', slug='cheap-ring', price=10, quantity=5,
                                   size=15, color='Silver', category=sub)
    pricey = Product.objects.create(title='Pricey ring', slug='pricey-ring', price=99.5, quantity=2,
                                    size=20, color='Gold', category=sub)
    return parent, sub, cheap, pricey


class ModelTests(TestCase):
    def setUp(self):
        self.parent, self.sub, self.cheap, self.pricey = make_catalog()

    def test_absolute_urls(self):
        self.assertEqual(self.sub.get_absolute_url(), '/category/silver-rings/')
        self.assertEqual(self.cheap.get_absolute_url(), '/product/cheap-ring/')

    def test_product_without_photo_uses_placeholder(self):
        self.assertIn('Image-not-found', self.cheap.get_first_photo())

    def test_order_total(self):
        user = User.objects.create_user('buyer', password='pw-12345-xyz')
        order = Order.objects.create(user=user)
        OrderItem.objects.create(order=order, product=self.cheap, price=10, quantity=3)
        OrderItem.objects.create(order=order, product=self.pricey, price=99.5, quantity=1)
        self.assertEqual(order.get_total(), 129.5)


class CatalogViewTests(TestCase):
    def setUp(self):
        self.parent, self.sub, self.cheap, self.pricey = make_catalog()

    def test_index_ok(self):
        self.assertEqual(self.client.get(reverse('index')).status_code, 200)

    def test_category_lists_subcategory_products(self):
        response = self.client.get(reverse('category_detail', args=['rings']))
        self.assertEqual(set(response.context['products']), {self.cheap, self.pricey})

    def test_category_sort_by_price(self):
        url = reverse('category_detail', args=['rings'])
        asc = list(self.client.get(url, {'sort': 'price'}).context['products'])
        desc = list(self.client.get(url, {'sort': '-price'}).context['products'])
        self.assertEqual(asc, [self.cheap, self.pricey])
        self.assertEqual(desc, [self.pricey, self.cheap])

    def test_category_filter_by_subcategory(self):
        other_sub = Category.objects.create(title='Gold rings', slug='gold-rings', parent=self.parent)
        gold = Product.objects.create(title='Gold ring', slug='gold-ring', price=300, category=other_sub)
        response = self.client.get(reverse('category_detail', args=['rings']), {'type': 'gold-rings'})
        self.assertEqual(list(response.context['products']), [gold])

    def test_invalid_sort_value_is_ignored(self):
        response = self.client.get(reverse('category_detail', args=['rings']), {'sort': 'nonexistent_field'})
        self.assertEqual(response.status_code, 200)

    def test_unknown_category_returns_404(self):
        self.assertEqual(self.client.get(reverse('category_detail', args=['nope'])).status_code, 404)

    def test_product_page_shows_related_products_without_itself(self):
        response = self.client.get(reverse('product_page', args=['cheap-ring']))
        self.assertEqual(response.status_code, 200)
        self.assertNotIn(self.cheap, response.context['products'])
        self.assertIn(self.pricey, response.context['products'])

    def test_product_page_with_no_related_products(self):
        self.pricey.delete()
        self.assertEqual(self.client.get(reverse('product_page', args=['cheap-ring'])).status_code, 200)


class AuthTests(TestCase):
    def test_registration_creates_user_and_logs_in(self):
        response = self.client.post(reverse('registration'), {
            'username': 'newuser', 'email': 'n@example.com',
            'password1': 'S3cure-pass-987', 'password2': 'S3cure-pass-987'})
        self.assertRedirects(response, reverse('index'))
        self.assertTrue(User.objects.filter(username='newuser').exists())
        self.assertIn('_auth_user_id', self.client.session)

    def test_registration_with_mismatched_passwords_fails(self):
        self.client.post(reverse('registration'), {
            'username': 'newuser', 'email': 'n@example.com',
            'password1': 'S3cure-pass-987', 'password2': 'different'})
        self.assertFalse(User.objects.filter(username='newuser').exists())

    def test_login_and_logout(self):
        User.objects.create_user('buyer', password='S3cure-pass-987')
        response = self.client.post(reverse('login'), {'username': 'buyer', 'password': 'S3cure-pass-987'})
        self.assertRedirects(response, reverse('index'))
        self.assertIn('_auth_user_id', self.client.session)
        self.client.get(reverse('logout'))
        self.assertNotIn('_auth_user_id', self.client.session)

    def test_login_with_wrong_password(self):
        User.objects.create_user('buyer', password='S3cure-pass-987')
        response = self.client.post(reverse('login'), {'username': 'buyer', 'password': 'wrong'})
        self.assertRedirects(response, reverse('login_registration'))
        self.assertNotIn('_auth_user_id', self.client.session)


class CartTests(TestCase):
    def setUp(self):
        _, _, self.cheap, self.pricey = make_catalog()

    def test_add_to_cart(self):
        self.client.post(reverse('cart_add', args=['cheap-ring']), {'quantity': 2})
        response = self.client.get(reverse('cart_detail'))
        self.assertEqual(response.context['total'], 20)
        self.assertEqual(response.context['items'][0]['quantity'], 2)

    def test_quantity_is_capped_by_stock(self):
        self.client.post(reverse('cart_add', args=['pricey-ring']), {'quantity': 50})
        response = self.client.get(reverse('cart_detail'))
        self.assertEqual(response.context['items'][0]['quantity'], 2)

    def test_out_of_stock_product_is_not_added(self):
        self.cheap.quantity = 0
        self.cheap.save()
        self.client.post(reverse('cart_add', args=['cheap-ring']), {'quantity': 1})
        self.assertEqual(self.client.get(reverse('cart_detail')).context['items'], [])

    def test_invalid_quantity_falls_back_to_one(self):
        self.client.post(reverse('cart_add', args=['cheap-ring']), {'quantity': 'abc'})
        self.assertEqual(self.client.get(reverse('cart_detail')).context['items'][0]['quantity'], 1)

    def test_update_and_remove(self):
        self.client.post(reverse('cart_add', args=['cheap-ring']), {'quantity': 1})
        self.client.post(reverse('cart_update', args=['cheap-ring']), {'quantity': 4})
        self.assertEqual(self.client.get(reverse('cart_detail')).context['total'], 40)
        self.client.post(reverse('cart_remove', args=['cheap-ring']))
        self.assertEqual(self.client.get(reverse('cart_detail')).context['items'], [])

    def test_buy_button_redirects_to_cart(self):
        response = self.client.post(reverse('cart_add', args=['cheap-ring']), {'quantity': 1, 'buy': 1})
        self.assertRedirects(response, reverse('cart_detail'))

    def test_cart_add_requires_post(self):
        self.assertEqual(self.client.get(reverse('cart_add', args=['cheap-ring'])).status_code, 405)


@override_settings(STRIPE_SECRET_KEY='sk_test_dummy', STRIPE_WEBHOOK_SECRET='whsec_dummy',
                   SITE_URL='http://testserver')
class CheckoutTests(TestCase):
    def setUp(self):
        _, _, self.cheap, self.pricey = make_catalog()
        self.user = User.objects.create_user('buyer', password='S3cure-pass-987')

    def _fill_cart(self):
        self.client.post(reverse('cart_add', args=['cheap-ring']), {'quantity': 2})
        self.client.post(reverse('cart_add', args=['pricey-ring']), {'quantity': 1})

    def test_checkout_requires_login(self):
        self._fill_cart()
        response = self.client.post(reverse('checkout'))
        self.assertRedirects(response, reverse('login_registration') + '?next=' + reverse('checkout'),
                             fetch_redirect_response=False)
        self.assertEqual(Order.objects.count(), 0)

    def test_empty_cart_does_not_create_order(self):
        self.client.force_login(self.user)
        response = self.client.post(reverse('checkout'))
        self.assertRedirects(response, reverse('cart_detail'))
        self.assertEqual(Order.objects.count(), 0)

    @patch('shop.views.stripe.checkout.Session.create')
    def test_checkout_creates_order_and_redirects_to_stripe(self, create):
        create.return_value = MagicMock(id='cs_test_123', url='https://checkout.stripe.com/pay/cs_test_123')
        self.client.force_login(self.user)
        self._fill_cart()
        response = self.client.post(reverse('checkout'))
        self.assertRedirects(response, 'https://checkout.stripe.com/pay/cs_test_123',
                             fetch_redirect_response=False)

        order = Order.objects.get()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(order.stripe_session_id, 'cs_test_123')
        self.assertEqual(order.get_total(), 119.5)

        kwargs = create.call_args.kwargs
        amounts = sorted(i['price_data']['unit_amount'] * i['quantity'] for i in kwargs['line_items'])
        self.assertEqual(amounts, [2000, 9950])
        self.assertEqual(kwargs['client_reference_id'], str(order.pk))

    @patch('shop.views.stripe.checkout.Session.create', side_effect=stripe.APIConnectionError('down'))
    def test_stripe_failure_cancels_order(self, create):
        self.client.force_login(self.user)
        self._fill_cart()
        response = self.client.post(reverse('checkout'))
        self.assertRedirects(response, reverse('cart_detail'))
        self.assertEqual(Order.objects.get().status, Order.Status.CANCELLED)

    def test_success_page_clears_cart(self):
        self._fill_cart()
        self.client.get(reverse('checkout_success'))
        self.assertEqual(self.client.get(reverse('cart_detail')).context['items'], [])


@override_settings(STRIPE_WEBHOOK_SECRET='whsec_dummy')
class WebhookTests(TestCase):
    def setUp(self):
        _, _, self.cheap, _ = make_catalog()
        user = User.objects.create_user('buyer', password='S3cure-pass-987')
        self.order = Order.objects.create(user=user)
        OrderItem.objects.create(order=self.order, product=self.cheap, price=10, quantity=2)

    def _post(self, event):
        return self.client.post(reverse('stripe_webhook'), data=json.dumps(event),
                                content_type='application/json', HTTP_STRIPE_SIGNATURE='sig')

    def _completed_event(self):
        return {'type': 'checkout.session.completed',
                'data': {'object': {'client_reference_id': str(self.order.pk)}}}

    def test_invalid_signature_is_rejected(self):
        response = self._post(self._completed_event())
        self.assertEqual(response.status_code, 400)
        self.order.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PENDING)

    @patch('shop.views.stripe.Webhook.construct_event')
    def test_completed_payment_marks_order_paid_and_reduces_stock(self, construct):
        construct.return_value = self._completed_event()
        self.assertEqual(self._post({}).status_code, 200)
        self.order.refresh_from_db()
        self.cheap.refresh_from_db()
        self.assertEqual(self.order.status, Order.Status.PAID)
        self.assertEqual(self.cheap.quantity, 3)

    @patch('shop.views.stripe.Webhook.construct_event')
    def test_duplicate_webhook_does_not_reduce_stock_twice(self, construct):
        construct.return_value = self._completed_event()
        self._post({})
        self._post({})
        self.cheap.refresh_from_db()
        self.assertEqual(self.cheap.quantity, 3)

    def test_webhook_requires_post(self):
        self.assertEqual(self.client.get(reverse('stripe_webhook')).status_code, 405)
