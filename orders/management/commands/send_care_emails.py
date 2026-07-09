"""
Care follow-up: one week after delivery, send a gentle leather-care email
with a link to the Care Guide. Run daily (cron / Render Cron Job):

    python manage.py send_care_emails
"""
from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from orders.emails import send_care_followup
from orders.models import Order


class Command(BaseCommand):
    help = 'Send leather-care follow-up emails for orders delivered 7+ days ago.'

    def add_arguments(self, parser):
        parser.add_argument(
            '--days', type=int, default=7,
            help='Days after delivery before the email is sent (default: 7)',
        )

    def handle(self, *args, **options):
        cutoff = timezone.now() - timedelta(days=options['days'])
        orders = Order.objects.filter(
            paid=True,
            status='delivered',
            care_email_sent=False,
            delivered_at__lte=cutoff,
        ).exclude(email='')

        sent, failed = 0, 0
        for order in orders:
            try:
                send_care_followup(order)
                order.care_email_sent = True
                order.save(update_fields=['care_email_sent'])
                sent += 1
            except Exception as e:
                failed += 1
                self.stderr.write(f'Order {order.id}: {e}')

        self.stdout.write(self.style.SUCCESS(
            f'Care emails: {sent} sent, {failed} failed, '
            f'{orders.count() - sent - failed} skipped.'
        ))
