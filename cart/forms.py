from django import forms

PRODUCT_QUANTITY_CHOICES = [(i, str(i)) for i in range(1, 11)]

class CartAddProductForm(forms.Form):
    quantity = forms.TypedChoiceField(
        choices=PRODUCT_QUANTITY_CHOICES,
        coerce=int,
        widget=forms.Select(attrs={'class': 'form-select form-select-sm'})
    )
    
    size = forms.ChoiceField(
        widget=forms.Select(attrs={'class': 'form-select form-select-sm'})
    )
    
    override = forms.BooleanField(required=False, initial=False, widget=forms.HiddenInput)

    def __init__(self, *args, **kwargs):
        # 1. Intercept the product object (if passed) before the standard form initialization
        product = kwargs.pop('product', None)
        super(CartAddProductForm, self).__init__(*args, **kwargs)

        # 2. Sizes come from the product's single source of truth (store.sizes),
        #    so the choices a customer sees always match the ProductVariant rows
        #    that actually hold stock. Default for products without one: Standard.
        if product:
            self.fields['size'].choices = product.offered_sizes()
        else:
            self.fields['size'].choices = [('Standard', 'Standard Size')]