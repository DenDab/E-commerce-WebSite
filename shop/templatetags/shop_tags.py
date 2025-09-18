from django import template
from shop.models import Category

register = template.Library()

@register.simple_tag()
def get_subcategories(category):
    return Category.objects.filter(parent=category)

@register.simple_tag()
def get_sorted():
    sorters = [
        {
            'title' : 'Price',
            'sorters' : [
                ('price', 'ascending order'),
                ('-price', 'descending order')
            ]
        },
        {
            'title' : 'Color',
            'sorters' : [
                ('color', 'from A to Z'),
                ('-color', 'from Z to A')
            ]
        },
        {
            'title' : 'Size',
            'sorters' : [
                ('size', 'ascending order'),
                ('-size', 'descending order')
            ]
        }

    ]

    return sorters