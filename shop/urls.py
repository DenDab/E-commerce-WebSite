from django.urls import path
from . import views

urlpatterns = [
    path('', views.Index.as_view(), name='index'),
    path('shop/', views.Shop.as_view(), name='shop'),
    path('about/', views.About.as_view(), name='about'),
    path('contact/', views.contact, name='contact'),
    path('category/<slug:slug>/', views.SubCategories.as_view(), name='category_detail'),
    path('product/<slug:slug>/', views.ProductPage.as_view(), name='product_page'),

    path('login_registration/', views.login_registration, name='login_registration'),
    path('login/', views.user_login, name='login'),
    path('logout/', views.user_logout, name='logout'),
    path('registration/', views.registration, name='registration'),

    path('cart/', views.cart_detail, name='cart_detail'),
    path('cart/add/<slug:slug>/', views.cart_add, name='cart_add'),
    path('cart/update/<slug:slug>/', views.cart_update, name='cart_update'),
    path('cart/remove/<slug:slug>/', views.cart_remove, name='cart_remove'),

    path('checkout/', views.checkout, name='checkout'),
    path('checkout/success/', views.checkout_success, name='checkout_success'),
    path('checkout/cancel/', views.checkout_cancel, name='checkout_cancel'),
    path('stripe/webhook/', views.stripe_webhook, name='stripe_webhook'),
]
