from django.shortcuts import render, redirect, get_object_or_404
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST
from django.contrib import messages
from django.http import JsonResponse

from store.models import Product
from core.http import safe_referer
from .cart import Cart
from .forms import CartAddProductForm


@require_POST
def cart_add(request, product_id):
    cart = Cart(request)
    product = get_object_or_404(Product, id=product_id, is_available=True)
    form = CartAddProductForm(request.POST, product=product)

    if form.is_valid():
        cd = form.cleaned_data
        requested_quantity = cd['quantity']
        engraving = ''
        if product.is_engravable:
            engraving = request.POST.get('engraving', '').strip()[:15]

        pieces_before = len(cart)
        actual_quantity = cart.add(
            product=product,
            quantity=requested_quantity,
            size=cd['size'],
            override_quantity=cd['override'],
            engraving=engraving,
        )

        variant_stock = product.sellable_stock(cd['size'])

        if actual_quantity == 0:
            level, text = messages.ERROR, _('"%(name)s" (size %(size)s) is out of stock.') % {
                'name': product.name, 'size': cd['size'],
            }
        elif cd['override'] and actual_quantity < requested_quantity:
            level, text = messages.WARNING, _(
                'Only %(stock)s available. Quantity set to %(quantity)s.'
            ) % {'stock': variant_stock, 'quantity': actual_quantity}
        elif cd['override']:
            level, text = messages.INFO, _('Quantity updated for "%(name)s".') % {'name': product.name}
        elif len(cart) - pieces_before < requested_quantity:
            level, text = messages.WARNING, _(
                'Only %(stock)s in stock. Your bag holds all of them.'
            ) % {'stock': variant_stock}
        else:
            level, text = messages.SUCCESS, _('"%(name)s" added to your bag.') % {'name': product.name}

        # The product page adds without a reload and shows the note next to the button.
        if request.headers.get('X-Requested-With') == 'XMLHttpRequest':
            added = level == messages.SUCCESS
            return JsonResponse({
                'added': added,
                'note': '' if added else text,
                'count': len(cart),
            })
        messages.add_message(request, level, text)

    return redirect(safe_referer(request, 'cart:cart_detail'))


@require_POST
def cart_remove(request, item_key):
    cart = Cart(request)
    cart.remove(item_key)
    return redirect('cart:cart_detail')


def cart_detail(request):
    cart = Cart(request)
    # Materialise once: __iter__ yields fresh copies, so forms must be
    # attached to a concrete list that the template will iterate.
    cart_items = list(cart)
    for item in cart_items:
        item['update_quantity_form'] = CartAddProductForm(
            initial={
                'quantity': item['quantity'],
                'size': item['size'],
                'override': True
            },
            product=item['product']
        )
    return render(request, 'cart/detail.html', {
        'cart': cart,
        'cart_items': cart_items,
    })
