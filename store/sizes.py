"""
Single source of truth for product sizes.

Both the storefront (cart/forms.py) and the admin variant auto-generation
use these definitions, so the sizes a customer can pick always match the
ProductVariant rows that actually carry stock. Keep size *values* (the first
item of each tuple) identical to ProductVariant.size choices.
"""

# size_type -> list of (value, human_label)
SIZE_DEFINITIONS = {
    'standard': [('Standard', 'Standard Size')],
    'clothing': [(s, s) for s in ('XS', 'S', 'M', 'L', 'XL', 'XXL')],
    'jacket': [
        ('S', 'Small (48)'),
        ('M', 'Medium (50)'),
        ('L', 'Large (52)'),
        ('XL', 'Extra Large (54)'),
        ('XXL', 'XXL (56)'),
    ],
    'shoes': [(str(i), f'Size {i}') for i in range(39, 46)],
    'ring': [(str(i), f'Size {i}') for i in range(15, 23)],
    'belt': [(str(i), f'{i} cm') for i in (85, 90, 95, 100, 105)],
    'hat': [(str(i), f'{i} cm') for i in range(55, 62)],
}

# Choices for the Product.size_type admin field. 'auto' = infer from category.
SIZE_TYPE_CHOICES = (
    [('auto', 'Auto (from category)')]
    + [(key, key.title()) for key in SIZE_DEFINITIONS]
)


def infer_size_type(category):
    """Mirror the historical category-name logic used on the storefront."""
    if category is None:
        return 'standard'
    cat_name = category.name.lower()
    parent_name = category.parent.name.lower() if category.parent else ''
    combined = f'{cat_name} {parent_name}'

    if 'shoe' in combined or 'boot' in combined:
        return 'shoes'
    if 'ring' in combined:
        return 'ring'
    if 'belt' in combined:
        return 'belt'
    if 'hat' in combined:
        return 'hat'
    if 'jacket' in combined:
        return 'jacket'
    return 'standard'


def size_choices_for(size_type):
    """Return the (value, label) list for a resolved size_type."""
    return SIZE_DEFINITIONS.get(size_type, SIZE_DEFINITIONS['standard'])
