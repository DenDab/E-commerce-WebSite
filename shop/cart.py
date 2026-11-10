from .models import Product

CART_SESSION_KEY = 'cart'


class Cart:
    """Session-based shopping cart: {product_id: quantity}."""

    def __init__(self, request):
        self.session = request.session
        self.data = self.session.setdefault(CART_SESSION_KEY, {})

    def add(self, product, quantity=1):
        """Add a product, never exceeding the stock. Returns the resulting quantity."""
        key = str(product.pk)
        new_qty = min(self.data.get(key, 0) + quantity, product.quantity)
        if new_qty > 0:
            self.data[key] = new_qty
            self._save()
        return new_qty

    def set_quantity(self, product, quantity):
        key = str(product.pk)
        if quantity <= 0:
            self.remove(product)
        else:
            self.data[key] = min(quantity, product.quantity)
            self._save()

    def remove(self, product):
        if self.data.pop(str(product.pk), None) is not None:
            self._save()

    def clear(self):
        self.session[CART_SESSION_KEY] = {}
        self.data = self.session[CART_SESSION_KEY]
        self.session.modified = True

    def items(self):
        """List of dicts with product, quantity and cost."""
        products = Product.objects.filter(pk__in=self.data.keys())
        result = []
        for product in products:
            quantity = self.data[str(product.pk)]
            result.append({'product': product, 'quantity': quantity, 'cost': product.price * quantity})
        return result

    def get_total(self):
        return sum(item['cost'] for item in self.items())

    def __len__(self):
        return sum(self.data.values())

    def _save(self):
        self.session.modified = True
