from django.db import models
from django.urls import reverse
from django.contrib.auth.models import User

class Category(models.Model):
    title = models.CharField(max_length=150, verbose_name="Category name")
    image = models.ImageField(upload_to='categories/', null=True, blank=True, verbose_name="Image")
    slug = models.SlugField(unique=True, null=True)
    parent = models.ForeignKey('self', on_delete=models.CASCADE, null=True, blank=True, verbose_name='Parent category', related_name='subcategories')


    def get_absolute_url(self):
        """Link to the category page"""
        return reverse('category_detail', kwargs={'slug': self.slug})


    def __str__(self):
        return self.title


    def __repr__(self):
        return f'Category: pk={self.pk}, title={self.title}'

    def get_parent_category_photo(self):
        """Category image URL, or a placeholder if there is none"""
        if self.image:
            return self.image.url
        else:
            return "https://upload.wikimedia.org/wikipedia/commons/a/a3/Image-not-found.png?20210521171500"


    class Meta:
        verbose_name = 'Category'
        verbose_name_plural = 'Categories'

class Product(models.Model):
    title = models.CharField(max_length=255, verbose_name='Product name')
    price = models.FloatField(verbose_name='Price')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Created at')
    watched = models.IntegerField(default=0, verbose_name='Views')
    quantity = models.IntegerField(default=0, verbose_name='Quantity in stock')
    info =models.TextField(default='Description', verbose_name='Product description')
    category = models.ForeignKey(Category, on_delete=models.CASCADE, verbose_name='Category', related_name='products')
    slug = models.SlugField(unique=True, null=True)
    size = models.IntegerField(default=30, verbose_name='Size (mm)')
    color = models.CharField(max_length=30, default='Silver', verbose_name='Color/Material')

    def get_absolute_url(self):
        return reverse('product_page', kwargs={'slug': self.slug})

    def get_first_photo(self):
        if self.images.first():
            return self.images.first().image.url
        else:
            return "https://upload.wikimedia.org/wikipedia/commons/a/a3/Image-not-found.png?20210521171500"

    def __str__(self):
        return self.title


    def __repr__(self):
        return f'Product: pk={self.pk}, title={self.title}, price={self.price}'


    class Meta:
        verbose_name = 'Product'
        verbose_name_plural = 'Products'


class Gallery(models.Model):
    image = models.ImageField(upload_to='products/', verbose_name='Image')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='images')

    class Meta:
        verbose_name = 'Image'
        verbose_name_plural = 'Product gallery'



class Order(models.Model):
    """Customer order paid through Stripe Checkout."""

    class Status(models.TextChoices):
        PENDING = 'pending', 'Awaiting payment'
        PAID = 'paid', 'Paid'
        CANCELLED = 'cancelled', 'Cancelled'

    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name='orders', verbose_name='Customer')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Created at')
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING, verbose_name='Status')
    stripe_session_id = models.CharField(max_length=255, blank=True, default='', verbose_name='Stripe session')

    def get_total(self):
        return sum(item.get_cost() for item in self.items.all())

    def __str__(self):
        return f'Order #{self.pk} ({self.get_status_display()})'

    class Meta:
        verbose_name = 'Order'
        verbose_name_plural = 'Orders'
        ordering = ('-created_at',)


class ContactMessage(models.Model):
    """Message sent through the contact page."""
    name = models.CharField(max_length=100, verbose_name='Name')
    email = models.EmailField(verbose_name='Email')
    subject = models.CharField(max_length=200, verbose_name='Subject')
    message = models.TextField(verbose_name='Message')
    created_at = models.DateTimeField(auto_now_add=True, verbose_name='Date')

    def __str__(self):
        return f'{self.name}: {self.subject}'

    class Meta:
        verbose_name = 'Contact message'
        verbose_name_plural = 'Contact messages'
        ordering = ('-created_at',)


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items')
    product = models.ForeignKey(Product, on_delete=models.PROTECT, related_name='order_items')
    price = models.FloatField(verbose_name='Price at time of order')
    quantity = models.PositiveIntegerField(default=1, verbose_name='Quantity')

    def get_cost(self):
        return self.price * self.quantity

    def __str__(self):
        return f'{self.product} x {self.quantity}'

    class Meta:
        verbose_name = 'Order item'
        verbose_name_plural = 'Order items'
