"""Clear cached mannequin try-on previews so they regenerate fresh.

Use after swapping the mannequin photo or changing product images — the cache
is keyed per (product, mannequin) and won't otherwise notice the new image.

Examples:
    python manage.py clear_tryon_cache              # clear all
    python manage.py clear_tryon_cache --product 70 # clear one product
"""
from django.core.management.base import BaseCommand

from store.models import MannequinTryOn


class Command(BaseCommand):
    help = 'Delete cached mannequin try-on previews so they regenerate on next view.'

    def add_arguments(self, parser):
        parser.add_argument('--product', type=int, default=None,
                            help='Only clear previews for this product id.')

    def handle(self, *args, **options):
        qs = MannequinTryOn.objects.all()
        if options['product'] is not None:
            qs = qs.filter(product_id=options['product'])
        count = qs.count()
        qs.delete()
        self.stdout.write(self.style.SUCCESS(
            f'Cleared {count} cached try-on preview(s). They will regenerate on next view.'
        ))
