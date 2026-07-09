"""
Create missing per-size ProductVariant rows for every product, based on each
product's resolved size type (store/sizes.py). Existing rows and their stock
are never touched. No-size ('standard') products are skipped.

    python manage.py generate_variants            # add missing sizes
    python manage.py generate_variants --dry-run  # preview, no writes
    python manage.py generate_variants --prune    # also delete stale sizes

--prune removes variant rows whose size is no longer part of the product's set
(e.g. an old 'Standard' on a hat that now uses cm). It deletes those rows and
their stock, so it is off by default. Combine with --dry-run to preview first.
"""
from django.core.management.base import BaseCommand
from store.models import Product


class Command(BaseCommand):
    help = 'Auto-create (and optionally prune) size variants from each size type.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--dry-run', action='store_true',
            help='Report changes without writing to the database.',
        )
        parser.add_argument(
            '--prune', action='store_true',
            help='Also delete variant rows whose size is no longer in the set.',
        )

    def handle(self, *args, **options):
        dry_run = options['dry_run']
        prune = options['prune']
        prefix = '[dry-run] ' if dry_run else ''
        total_created = total_deleted = touched = 0

        for product in Product.objects.all():
            size_type = product.resolved_size_type()
            if size_type == 'standard':
                continue

            existing = {v.size for v in product.variants.all()}
            wanted = [value for value, _label in product.size_choices()]
            missing = [s for s in wanted if s not in existing]
            stale = [s for s in existing if s not in wanted] if prune else []

            if not missing and not stale:
                continue

            touched += 1
            parts = []
            if missing:
                parts.append(f'+ {", ".join(missing)}')
            if stale:
                parts.append(f'- {", ".join(sorted(stale))}')
            self.stdout.write(f'{prefix}{product.name} ({size_type}): {"  ".join(parts)}')

            total_created += len(missing)
            total_deleted += len(stale)
            if not dry_run:
                product.generate_variants()
                if stale:
                    product.variants.filter(size__in=stale).delete()

        verb = 'would be' if dry_run else ''
        self.stdout.write(self.style.SUCCESS(
            f'\n{total_created} created{verb and " (planned)"}, '
            f'{total_deleted} deleted across {touched} product(s).'
        ))
