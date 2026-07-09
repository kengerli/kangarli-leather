"""
Auto-fill per-size stock for product variants with a realistic distribution:

  * Cheaper products carry more stock; expensive pieces are scarce.
  * Middle sizes (M/L, mid-cm) are stocked deeper than the extremes
    (XS/XXL, smallest/largest) — a simple bell curve.

By default it only fills variants whose stock is currently 0, so any numbers
you set by hand are left alone. Use --overwrite to recompute every variant.

    python manage.py fill_stock --dry-run     # preview, no writes
    python manage.py fill_stock               # fill zero-stock variants
    python manage.py fill_stock --overwrite   # recompute all variants
"""
from django.core.management.base import BaseCommand
from store.models import Product

# price ceiling (AZN, exclusive) -> base stock for the deepest (middle) size
PRICE_TIERS = [
    (300, 25),
    (800, 18),
    (2000, 12),
    (5000, 7),
    (10000, 3),
]
EXPENSIVE_BASE = 2          # for everything >= last ceiling
EDGE_WEIGHT = 0.35          # extreme sizes get ~35% of the middle's depth


def base_for_price(price):
    for ceiling, base in PRICE_TIERS:
        if price < ceiling:
            return base
    return EXPENSIVE_BASE


def size_weight(index, count):
    """1.0 at the centre size, falling to EDGE_WEIGHT at the extremes."""
    if count <= 1:
        return 1.0
    half = (count - 1) / 2
    distance = abs(index - half) / half        # 0 centre .. 1 edge
    return 1.0 - distance * (1.0 - EDGE_WEIGHT)


class Command(BaseCommand):
    help = 'Auto-fill variant stock: cheaper = more, middle sizes = deeper.'

    def add_arguments(self, parser):
        parser.add_argument('--dry-run', action='store_true',
                            help='Show planned stock without writing.')
        parser.add_argument('--overwrite', action='store_true',
                            help='Recompute every variant, not just zero-stock ones.')

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        overwrite = options['overwrite']
        prefix = '[dry-run] ' if dry_run else ''
        changed_variants = touched_products = 0

        for product in Product.objects.all():
            variants = list(product.variants.all())
            if not variants:
                continue

            order = [value for value, _label in product.size_choices()]
            count = len(order)
            base = base_for_price(float(product.price))

            plan = []
            for variant in variants:
                if not overwrite and variant.stock != 0:
                    continue
                if variant.size in order:
                    weight = size_weight(order.index(variant.size), count)
                else:
                    weight = EDGE_WEIGHT  # stale/odd size -> minimal
                new_stock = max(1, round(base * weight))
                if new_stock != variant.stock:
                    plan.append((variant, new_stock))

            if not plan:
                continue

            touched_products += 1
            summary = ', '.join(f'{v.size}={s}' for v, s in plan)
            self.stdout.write(
                f'{prefix}{product.name} ({product.price} AZN): {summary}'
            )
            changed_variants += len(plan)

            if not dry_run:
                for variant, new_stock in plan:
                    variant.stock = new_stock
                    variant.save(update_fields=['stock'])

        verb = 'would be updated' if dry_run else 'updated'
        self.stdout.write(self.style.SUCCESS(
            f'\n{changed_variants} variant(s) {verb} across {touched_products} product(s).'
        ))
