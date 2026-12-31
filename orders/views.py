import logging

import stripe
import datetime
from django.conf import settings
from django.db import transaction
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.urls import reverse
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string
from django.utils import timezone
from django.core.paginator import Paginator
from django_ratelimit.decorators import ratelimit

from .models import OrderItem, Order
from .forms import OrderCreateForm
from .emails import send_premium_invoice
from cart.cart import Cart
from store.models import ProductVariant

stripe.api_key = settings.STRIPE_SECRET_KEY
logger = logging.getLogger(__name__)


# 10 order submissions per minute per authenticated user
@login_required
@ratelimit(key='user', rate='10/m', method='POST', block=True)
def order_create(request):
    cart = Cart(request)
    # Materialised: iterating also prunes products hidden since they were added
    items = list(cart)
    if not items:
        return redirect('store:product_list')

    if request.method == 'POST':
        form = OrderCreateForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                # Re-validate stock at checkout: the cart only caps quantity
                # at add-time, items can sell out before the order is placed.
                # select_for_update locks the variant rows until commit.
                # Lines differing only by engraving share one stock, so sum them.
                wanted = {}
                for item in items:
                    key = (item['product'].id, item['size'])
                    product, quantity = wanted.get(key, (item['product'], 0))
                    wanted[key] = (product, quantity + item['quantity'])

                insufficient = []
                for (_pid, size), (product, quantity) in sorted(
                    wanted.items(), key=lambda pair: pair[0]
                ):
                    variants = list(
                        ProductVariant.objects.select_for_update()
                        .filter(product=product)
                    )
                    if variants:
                        available = next(
                            (v.stock for v in variants if v.size == size), 0
                        )
                    else:
                        available = product.stock
                    if quantity > available:
                        insufficient.append((product.name, size, available))

                if insufficient:
                    for name, size, available in insufficient:
                        messages.error(
                            request,
                            f'"{name}" (size {size}): only {available} left in stock. '
                            f'Please update your cart.'
                        )
                    return redirect('cart:cart_detail')

                order = form.save(commit=False)
                order.user = request.user
                order.save()

                OrderItem.objects.bulk_create([
                    OrderItem(
                        order=order,
                        product=item['product'],
                        # unit_price includes the engraving fee when present
                        price=item['unit_price'],
                        quantity=item['quantity'],
                        size=item['size'],
                        engraving=item['engraving'],
                    )
                    for item in items
                ])

            request.session['order_id'] = order.id
            return redirect('orders:payment_process')
    else:
        form = OrderCreateForm(initial={
            'first_name': request.user.first_name,
            'last_name': request.user.last_name,
            'email': request.user.email,
        })

    subtotal = cart.get_total_price()
    delivery_fee = 0 if subtotal >= Order.FREE_DELIVERY_THRESHOLD else Order.DELIVERY_FEE
    return render(request, 'orders/order/create.html', {
        'cart': cart,
        'form': form,
        'delivery_fee': delivery_fee,
        'total_with_delivery': subtotal + delivery_fee,
    })


@login_required
def payment_process(request):
    order_id = request.session.get('order_id')
    order = get_object_or_404(Order, id=order_id, user=request.user)
    if order.paid:
        # Back button / second tab after paying: never charge the same order twice
        return redirect('orders:payment_done')

    if request.method == 'POST':
        success_url = request.build_absolute_uri(reverse('orders:payment_done'))
        cancel_url = request.build_absolute_uri(reverse('orders:payment_process'))

        line_items = []
        subtotal = 0
        for item in order.items.all():
            if item.product is None:
                continue
            item_name = item.product.name
            if item.engraving:
                item_name += f' — Engraved: "{item.engraving}"'
            line_items.append({
                'price_data': {
                    'currency': 'azn',
                    'unit_amount': int(item.price * 100),
                    'product_data': {'name': item_name},
                },
                'quantity': item.quantity,
            })
            subtotal += item.price * item.quantity

        # Delivery fee: free above the threshold (single source of truth: Order)
        if subtotal < Order.FREE_DELIVERY_THRESHOLD:
            line_items.append({
                'price_data': {
                    'currency': 'azn',
                    'unit_amount': Order.DELIVERY_FEE * 100,
                    'product_data': {'name': 'Delivery'},
                },
                'quantity': 1,
            })

        # Close the page opened by an earlier attempt, so that two tabs cannot
        # both be paid for one order.
        previous_session = request.session.pop('stripe_session_id', None)
        if previous_session:
            try:
                stripe.checkout.Session.expire(previous_session)
            except stripe.StripeError:
                logger.info('Checkout session for order %s was already closed', order.id)

        try:
            # No payment_method_types: Stripe automatically offers every method
            # enabled in the Dashboard — cards, Apple Pay, Google Pay, Link.
            checkout_session = stripe.checkout.Session.create(
                line_items=line_items,
                mode='payment',
                success_url=success_url,
                cancel_url=cancel_url,
                client_reference_id=order.id,
            )
            request.session['stripe_session_id'] = str(checkout_session.id)
            return redirect(checkout_session.url, code=303)
        except Exception:
            # Details go to the log; Stripe's message can expose configuration
            logger.exception('Stripe checkout failed for order %s', order.id)
            return render(request, 'store/error.html', status=502)

    delivery_fee = order.get_delivery_fee()
    total_with_delivery = order.get_total_with_delivery()
    return render(request, 'orders/payment/process.html', {
        'order': order,
        'delivery_fee': delivery_fee,
        'total_with_delivery': total_with_delivery,
    })


@login_required
def payment_done(request):
    """
    Stripe redirects the customer here after payment.
    Stock deduction and paid=True happen in the webhook (stripe_webhook)
    to avoid double-processing.
    """
    order_id = request.session.get('order_id')
    if order_id:
        cart = Cart(request)
        cart.clear()
        del request.session['order_id']
    return render(request, 'store/success.html')


@login_required
def order_certificate(request, order_id):
    """Download the Certificate of Authenticity for a paid order."""
    order = get_object_or_404(Order, id=order_id, user=request.user, paid=True)
    from django.http import HttpResponse
    from .certificate import build_certificate_pdf

    pdf_bytes = build_certificate_pdf(order)
    response = HttpResponse(pdf_bytes, content_type='application/pdf')
    response['Content-Disposition'] = (
        f'attachment; filename="kangarli-certificate-KL-{order.created:%Y}-{order.id:05d}.pdf"'
    )
    return response


@login_required
def user_orders(request):
    orders_qs = Order.objects.filter(user=request.user).order_by('-created')

    # ship_stage is now a real model property driven by Order.status
    for order in orders_qs:
        order.estimated_delivery = order.created + datetime.timedelta(days=5)

    paginator = Paginator(orders_qs, 5)
    page_obj = paginator.get_page(request.GET.get('page'))
    return render(request, 'orders/order/list.html', {'orders': page_obj})

