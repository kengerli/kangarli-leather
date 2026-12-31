"""Hand-prepared imagery for the storefront.

Both sets are keyed by the file name of the product's cover photo, not by the
product: when a photo is replaced in the admin, the old cut-out or close-up
simply stops matching and the page falls back to the new photo.
"""
from pathlib import PurePosixPath

from django.templatetags.static import static

# Covers with the white background removed (static/store/cut/<name>.webp)
CUTOUTS = {
    'hat5_uev7pm',
    'hat7_jqxkyq',
    'jacket10_jr0ji7',
    'jacket11_fbxjnn',
    'jacket12_CTmkpJ2_alkfxp',
    'jacket15_yao0l1',
    'jacket8_gmjytk',
    'jacket9_a1myp0',
    'wallet7_phmded',
}

# Close-ups of the leather (static/store/macro/<name>.webp)
MACROS = {
    'jacket11_fbxjnn',
    'jacket1_rotdnt',
    'jacket9_a1myp0',
    'shoe5_qnyfkc',
}

# Dressed on the studio model (static/store/fit/<name>.webp). Jackets are whole pictures,
# hats are transparent layers for the top half of the same frame.
FITTED = {
    'jacket': {
        'jacket10_jr0ji7',
        'jacket11_fbxjnn',
        'jacket12_CTmkpJ2_alkfxp',
        'jacket13_d9epxk',
        'jacket14_j5uccj',
        'jacket15_yao0l1',
        'jacket1_rotdnt',
        'jacket3_ow7ppq',
        'jacket8_gmjytk',
        'jacket9_a1myp0',
    },
    'hat': {
        'hat1_xccspa',
        'hat2_qgou4u',
        'hat3_zafppb',
        'hat4_mifwvf',
        'hat5_uev7pm',
        'hat6_ykulhy',
        'hat7_jqxkyq',
        'hat8_rthpbp',
        'hat9_vtau8d',
    },
}

# Pieces with a fixed place on the homepage; a missing one hides its block.
HOME_LEAD = 'crocodile-niloticus-brown-biker-jacket'
HOME_PAIR = (
    'old-gringo-wyoming',
    'horween-soft-horsehide-perfecto-jacket-with-detachable-collar',
)
HOME_MAKER = 'elnur-qasimov'


def _photo_name(product):
    return PurePosixPath(product.image.name).stem if product.image else ''


def cutout_url(product):
    name = _photo_name(product)
    return static(f'store/cut/{name}.webp') if name in CUTOUTS else ''


def macro_url(product):
    name = _photo_name(product)
    return static(f'store/macro/{name}.webp') if name in MACROS else ''


def fit_url(product, kind):
    name = _photo_name(product)
    return static(f'store/fit/{name}.webp') if name in FITTED[kind] else ''
