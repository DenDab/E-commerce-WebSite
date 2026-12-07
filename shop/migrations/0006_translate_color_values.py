from django.db import migrations

TRANSLATIONS = {
    'Серебро': 'Silver',
    'Описание': 'Description',
}


def forwards(apps, schema_editor):
    Product = apps.get_model('shop', 'Product')
    for ru, en in TRANSLATIONS.items():
        Product.objects.filter(color=ru).update(color=en)
        Product.objects.filter(info=ru).update(info=en)


def backwards(apps, schema_editor):
    Product = apps.get_model('shop', 'Product')
    for ru, en in TRANSLATIONS.items():
        Product.objects.filter(color=en).update(color=ru)
        Product.objects.filter(info=en).update(info=ru)


class Migration(migrations.Migration):

    dependencies = [
        ('shop', '0005_english_labels'),
    ]

    operations = [
        migrations.RunPython(forwards, backwards),
    ]
