import logging

import stripe
from django.conf import settings
from django.db import transaction
from django.http import HttpResponse
from django.views.decorators.csrf import csrf_exempt
from .models import Order
from .emails import send_premium_invoice
from store.models import ProductVariant

logger = logging.getLogger(__name__)


@csrf_exempt
def stripe_webhook(request):
    """Stripe webhook - idempotent, race-safe via select_for_update()."""
    payload = request.body
    sig_header = request.META.get('HTTP_STRIPE_SIGNATURE')

    try:
        event = stripe.Webhook.construct_event(
            payload, sig_header, settings.STRIPE_WEBHOOK_SECRET
        )
    except ValueError:
        return HttpResponse(status=400)
    except stripe.error.SignatureVerificationError:
        return HttpResponse(status=400)

    event_type = event.type if hasattr(event, 'type') else event.get('type')
    logger.info('Stripe webhook event: %s', event_type)

    # Delayed payment methods complete the session while still 'unpaid' and send
    # async_payment_succeeded only once the money has actually arrived.
    if event_type in ('checkout.session.completed',
                      'checkout.session.async_payment_succeeded'):
        session = event.data.object if hasattr(event, 'data') else event['data']['object']
        if getattr(session, 'payment_status', None) == 'unpaid':
            logger.info('Session completed but not paid yet; waiting')
            return HttpResponse(status=200)
        order_id = getattr(session, 'client_reference_id', None)
        logger.info('checkout.session.completed for order %r', order_id)

        if order_id:
            try:
                with transaction.atomic():
                    # Lock the row for the duration of the transaction so two
                    # concurrent deliveries cannot both deduct stock.
                    order = Order.objects.select_for_update().get(id=order_id)

                    # Mark paid + deduct stock only on the first transition.
                    if not order.paid:
                        order.paid = True
                        order.status = 'confirmed'
                        order.save(update_fields=['paid', 'status'])

                        for item in order.items.select_related('product').all():
                            if item.product is None:
                                continue
                            variants = list(
                                ProductVariant.objects.select_for_update()
                                .filter(product=item.product)
                            )
                            if variants:
                                variant = next(
                                    (v for v in variants if v.size == item.size), None
                                )
                                if variant is None:
                                    # Data error: the product is variant-managed but
                                    # this size has no row. Never touch the legacy
                                    # field here — that desyncs the two stock systems.
                                    logger.error(
                                        'Order %s: no variant for product %s size %r; '
                                        'stock not deducted — fix the variant data.',
                                        order.id, item.product_id, item.size,
                                    )
                                    continue
                                if variant.stock < item.quantity:
                                    logger.warning(
                                        'Oversell on order %s: product %s size %r '
                                        'stock %s < quantity %s',
                                        order.id, item.product_id, item.size,
                                        variant.stock, item.quantity,
                                    )
                                variant.stock = max(0, variant.stock - item.quantity)
                                variant.save(update_fields=['stock'])
                                # Keep the legacy field in sync with the variant sum
                                total = sum(v.stock for v in variants if v.pk != variant.pk)
                                total += variant.stock
                                type(item.product).objects.filter(
                                    pk=item.product_id
                                ).update(stock=total)
                            else:
                                # Product without variants: legacy field is the
                                # only stock source.
                                product = item.product
                                if product.stock < item.quantity:
                                    logger.warning(
                                        'Oversell on order %s: product %s '
                                        'stock %s < quantity %s',
                                        order.id, product.id,
                                        product.stock, item.quantity,
                                    )
                                product.stock = max(0, product.stock - item.quantity)
                                product.save(update_fields=['stock'])
                    else:
                        logger.info('Order %s already paid', order.id)

                # Invoice is sent exactly once, gated by invoice_sent (not paid),
                # so a duplicate delivery cannot skip an unsent invoice. Sent
                # outside the transaction so SMTP errors do not roll back payment.
                if not order.invoice_sent:
                    try:
                        logger.info('Sending invoice for order %s to %r', order.id, order.email)
                        send_premium_invoice(order)
                        order.invoice_sent = True
                        order.save(update_fields=['invoice_sent'])
                        logger.info('Invoice sent for order %s', order.id)
                    except Exception as e:
                        logger.error('Invoice email failed for order %s: %s', order.id, e)
                else:
                    logger.info('Invoice already sent for order %s', order.id)

            except Order.DoesNotExist:
                logger.warning('Order %s not found', order_id)
                return HttpResponse(status=404)

    return HttpResponse(status=200)
