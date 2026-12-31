"""Shorter product names and descriptions (store/copy/catalog_copy.json).

Slugs, prices and stock are untouched. A product is changed only while its text
is still the original one, so anything edited in the admin is left alone.
Reversible: `migrate store 0019` puts the original texts back.
"""
import json
from pathlib import Path

from django.db import migrations

COPY = Path(__file__).resolve().parent.parent / 'copy' / 'catalog_copy.json'


def _same(a, b):
    return ''.join(a.split()) == ''.join(b.split())


def _swap(apps, source, target):
    Product = apps.get_model('store', 'Product')
    copy = json.loads(COPY.read_text(encoding='utf-8'))
    for product in Product.objects.filter(slug__in=copy):
        text = copy[product.slug]
        if (_same(product.name, text[source + 'name'])
                and _same(product.description, text[source + 'description'])):
            product.name = text[target + 'name']
            product.description = text[target + 'description']
            product.save(update_fields=['name', 'description'])


def forwards(apps, schema_editor):
    _swap(apps, 'old_', '')


def backwards(apps, schema_editor):
    _swap(apps, '', 'old_')


class Migration(migrations.Migration):

    dependencies = [('store', '0019_productimage')]

    operations = [migrations.RunPython(forwards, backwards)]
