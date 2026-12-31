"""
Sitemap for search engines: products, categories and the static pages.

Sold-out products stay listed on purpose — the catalog never hides them
(see CLAUDE.md rule 3), so their URLs remain valid and indexable.
"""
from django.contrib.sitemaps import Sitemap
from django.urls import reverse

from .models import Category, Product


class ProductSitemap(Sitemap):
    changefreq = 'weekly'
    priority = 0.8

    def items(self):
        return Product.objects.filter(is_available=True)

    def lastmod(self, obj):
        return obj.created


class CategorySitemap(Sitemap):
    changefreq = 'weekly'
    priority = 0.6

    def items(self):
        return Category.objects.all()

    def location(self, obj):
        return reverse('store:product_list_by_category', args=[obj.slug])


class StaticViewSitemap(Sitemap):
    changefreq = 'monthly'
    priority = 0.5

    def items(self):
        return [
            'store:home',
            'store:product_list',
            'store:about',
            'store:maison',
            'store:leather_care',
            'store:contact',
            'store:ai_stylist',
            'store:fitting_room',
        ]

    def location(self, name):
        return reverse(name)


SITEMAPS = {
    'products': ProductSitemap,
    'categories': CategorySitemap,
    'static': StaticViewSitemap,
}
