import logging
from random import sample

import stripe
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.db.models import F, Q
from django.http import HttpResponse, HttpResponseBadRequest
from django.shortcuts import render, redirect, get_object_or_404
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST
from django.views.generic import ListView, DetailView, TemplateView

from .cart import Cart
from .forms import LoginForm, RegisterForm, ContactForm
from .models import Category, Product, Order, OrderItem

logger = logging.getLogger(__name__)

# Sorting is whitelisted: arbitrary ?sort= values must never reach order_by().
ALLOWED_SORT_FIELDS = {'price', '-price', 'color', '-color', 'size', '-size'}


class Index(ListView):
    """Home page"""
    model = Product
    context_object_name = 'categories'
    extra_context = {'title': 'Home'}
    template_name = 'shop/index.html'

    def get_queryset(self):
        """Top-level categories"""
        return Category.objects.filter(parent=None)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['top_products'] = Product.objects.order_by('-watched')[:8]
        return context


def products_of(category):
    """Products of the category itself and of its subcategories."""
    return Product.objects.filter(Q(category=category) | Q(category__parent=category))


def apply_sort(products, request):
    sort_field = request.GET.get('sort')
    if sort_field in ALLOWED_SORT_FIELDS:
        products = products.order_by(sort_field)
    return products


class SubCategories(ListView):
    """Category page: products of the category and its subcategories"""
    model = Product
    context_object_name = 'products'
    template_name = 'shop/category_page.html'

    def get_queryset(self):
        """Getting all products of the category, with filtering and sorting"""
        self.category = get_object_or_404(Category, slug=self.kwargs['slug'])
        products = products_of(self.category)
        if type_field := self.request.GET.get('type'):
            products = products.filter(category__slug=type_field)
        return apply_sort(products, self.request)

    def get_context_data(self, *, object_list=None, **kwargs):
        """Additional elements"""
        context = super().get_context_data(**kwargs)
        context['category'] = self.category
        context['title'] = self.category.title
        return context


class Shop(ListView):
    """Catalog of all products, filterable by top-level category"""
    model = Product
    context_object_name = 'products'
    template_name = 'shop/shop.html'
    paginate_by = 9

    def get_queryset(self):
        products = Product.objects.all()
        self.current_category = None
        if slug := self.request.GET.get('category'):
            self.current_category = get_object_or_404(Category, slug=slug)
            products = products_of(self.current_category)
        return apply_sort(products.order_by('-created_at'), self.request)

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context['title'] = 'Shop'
        context['categories'] = Category.objects.filter(parent=None)
        context['current_category'] = self.current_category
        return context


class About(TemplateView):
    template_name = 'shop/about.html'
    extra_context = {'title': 'About Us'}


def contact(request):
    """Contact page: messages are stored and visible in the admin."""
    if request.method == 'POST':
        form = ContactForm(request.POST)
        if form.is_valid():
            form.save()
            messages.success(request, 'Thank you! Your message has been sent.')
            return redirect('contact')
    else:
        form = ContactForm()
    return render(request, 'shop/contact.html', {'title': 'Contact', 'form': form})


class ProductPage(DetailView):
    """Output products on separate page"""
    model = Product
    context_object_name = 'product'
    template_name = 'shop/product_page.html'

    def get_context_data(self, **kwargs):
        """Additional elements"""
        context = super().get_context_data(**kwargs)
        product = self.object
        context['title'] = product
        related = list(Product.objects.filter(category=product.category).exclude(pk=product.pk))
        context['products'] = sample(related, min(5, len(related)))
        return context


# ---------- authentication ----------

def login_registration(request):
    context = {'title': 'Login or Register',
               'login_form': LoginForm(),
               'register_form': RegisterForm()}
    return render(request, 'shop/login_registration.html', context)


@require_POST
def user_login(request):
    """User Login"""
    form = LoginForm(data=request.POST)
    if form.is_valid():
        login(request, form.get_user())
        next_url = request.POST.get('next')
        # Only follow `next` if it points to this site (prevents open redirects).
        if next_url and url_has_allowed_host_and_scheme(
                next_url, allowed_hosts={request.get_host()}, require_https=request.is_secure()):
            return redirect(next_url)
        return redirect('index')
    messages.error(request, 'Invalid username or password')
    return redirect('login_registration')


def user_logout(request):
    """User Logout"""
    logout(request)
    return redirect('index')


@require_POST
def registration(request):
    """User Registration"""
    form = RegisterForm(data=request.POST)
    if form.is_valid():
        user = form.save()
        login(request, user)
        messages.success(request, 'Your account has been created')
        return redirect('index')
    for errors in form.errors.values():
        for error in errors:
            messages.error(request, error)
    return redirect('login_registration')


# ---------- cart ----------

def cart_detail(request):
    cart = Cart(request)
    return render(request, 'shop/cart.html', {
        'title': 'Cart', 'items': cart.items(), 'total': cart.get_total()})


@require_POST
def cart_add(request, slug):
    product = get_object_or_404(Product, slug=slug)
    try:
        quantity = max(1, int(request.POST.get('quantity', 1)))
    except ValueError:
        quantity = 1
    if product.quantity < 1:
        messages.error(request, 'This product is out of stock')
        return redirect(product.get_absolute_url())
    Cart(request).add(product, quantity)
    if request.POST.get('buy'):
        return redirect('cart_detail')
    messages.success(request, f'"{product}" was added to your cart')
    return redirect(product.get_absolute_url())


@require_POST
def cart_update(request, slug):
    product = get_object_or_404(Product, slug=slug)
    try:
        quantity = int(request.POST.get('quantity', 1))
    except ValueError:
        quantity = 1
    Cart(request).set_quantity(product, quantity)
    return redirect('cart_detail')


@require_POST
def cart_remove(request, slug):
    product = get_object_or_404(Product, slug=slug)
    Cart(request).remove(product)
    return redirect('cart_detail')


# ---------- checkout (Stripe Checkout: hosted payment page) ----------

@login_required(login_url='login_registration')
@require_POST
def checkout(request):
    """Create an Order from the cart and redirect to Stripe Checkout."""
    cart = Cart(request)
    items = cart.items()
    if not items:
        messages.error(request, 'Your cart is empty')
        return redirect('cart_detail')
    if not settings.STRIPE_SECRET_KEY:
        logger.error('STRIPE_SECRET_KEY is not set; checkout is unavailable')
        messages.error(request, 'Payment is temporarily unavailable: the payment system is not configured.'
                       + (' Set STRIPE_SECRET_KEY in the .env file.' if settings.DEBUG else ''))
        return redirect('cart_detail')

    with transaction.atomic():
        order = Order.objects.create(user=request.user)
        for item in items:
            OrderItem.objects.create(order=order, product=item['product'],
                                     price=item['product'].price, quantity=item['quantity'])

    stripe.api_key = settings.STRIPE_SECRET_KEY
    try:
        session = stripe.checkout.Session.create(
            mode='payment',
            line_items=[{
                'price_data': {
                    'currency': 'usd',
                    'product_data': {'name': item['product'].title},
                    'unit_amount': round(item['product'].price * 100),
                },
                'quantity': item['quantity'],
            } for item in items],
            client_reference_id=str(order.pk),
            metadata={'order_id': str(order.pk)},
            success_url=settings.SITE_URL + '/checkout/success/',
            cancel_url=settings.SITE_URL + '/checkout/cancel/',
        )
    except stripe.StripeError as exc:
        logger.exception('Stripe checkout session creation failed for order %s', order.pk)
        order.status = Order.Status.CANCELLED
        order.save(update_fields=['status'])
        error = 'Could not connect to the payment system. Please try again later.'
        if settings.DEBUG:
            error += f' [{type(exc).__name__}: {exc.user_message or exc}]'
        messages.error(request, error)
        return redirect('cart_detail')

    order.stripe_session_id = session.id
    order.save(update_fields=['stripe_session_id'])
    return redirect(session.url)


def checkout_success(request):
    Cart(request).clear()
    return render(request, 'shop/checkout_result.html', {
        'title': 'Payment', 'success': True})


def checkout_cancel(request):
    return render(request, 'shop/checkout_result.html', {
        'title': 'Payment', 'success': False})


@csrf_exempt
@require_POST
def stripe_webhook(request):
    """Stripe calls this after payment; the signature is verified before trusting the event."""
    try:
        event = stripe.Webhook.construct_event(
            request.body, request.META.get('HTTP_STRIPE_SIGNATURE', ''),
            settings.STRIPE_WEBHOOK_SECRET)
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponseBadRequest()

    if event['type'] == 'checkout.session.completed':
        order_id = event['data']['object'].get('client_reference_id')
        with transaction.atomic():
            order = Order.objects.select_for_update().filter(pk=order_id).first()
            if order and order.status == Order.Status.PENDING:
                order.status = Order.Status.PAID
                order.save(update_fields=['status'])
                for item in order.items.select_related('product'):
                    Product.objects.filter(pk=item.product_id).update(
                        quantity=F('quantity') - item.quantity)
    return HttpResponse(status=200)
