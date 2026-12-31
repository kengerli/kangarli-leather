from django.db import models
from django.utils import timezone
from django.utils.text import slugify
from django.conf import settings

from .sizes import SIZE_TYPE_CHOICES, infer_size_type, size_choices_for


class Category(models.Model):
    parent = models.ForeignKey('self', related_name='children', on_delete=models.CASCADE, blank=True, null=True)
    name = models.CharField(max_length=200)
    slug = models.SlugField(max_length=200, unique=True)

    class Meta:
        ordering = ['name']
        indexes = [
            models.Index(fields=['name']),
        ]
        verbose_name = 'category'
        verbose_name_plural = 'categories'

    def __str__(self):
        if self.parent:
            return f'{self.parent.name} -> {self.name}'
        return self.name


class Artisan(models.Model):
    name = models.CharField(max_length=150, verbose_name="Name or Brand")
    title = models.CharField(
        max_length=120, blank=True, verbose_name="Title / Tagline",
        help_text="Short signature line, e.g. 'The Jeweller of Exotic Skins'.",
    )
    region = models.CharField(max_length=100, verbose_name="Region", help_text="e.g., Baku, Sheki")
    description = models.TextField(verbose_name="Artisan Description")
    image = models.ImageField(
        upload_to='artisans/%Y/%m/%d', blank=True, verbose_name="Portrait / Logo",
        help_text="Optional. Shown on the Maison page; a monogram is used as fallback.",
    )
    slug = models.SlugField(
        max_length=160, unique=True, blank=True,
        help_text="Auto-generated from the name; used as the Maison page anchor.",
    )
    is_partner = models.BooleanField(
        default=False, verbose_name="Curated Partner",
        help_text="Tick for external partner brands (e.g. Hettabretz). They are shown "
                  "under 'Curated Partners', separately from in-house masters.",
    )
    display_order = models.PositiveIntegerField(
        default=0, verbose_name="Display order", help_text="Lower numbers appear first.",
    )

    class Meta:
        verbose_name = "Artisan"
        verbose_name_plural = "Artisans"
        ordering = ['display_order', 'name']

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            base = slugify(self.name) or "artisan"
            slug = base
            n = 2
            while Artisan.objects.exclude(pk=self.pk).filter(slug=slug).exists():
                slug = f"{base}-{n}"
                n += 1
            self.slug = slug
        super().save(*args, **kwargs)

    @property
    def display_photo(self):
        """Resolve a portrait URL: an uploaded image wins; otherwise look for a
        bundled static file named after the slug; otherwise return '' (the
        templates then fall back to an elegant monogram)."""
        if self.image:
            return self.image.url
        from django.contrib.staticfiles.finders import find
        from django.templatetags.static import static
        for ext in ("jpg", "jpeg", "png", "webp"):
            rel = f"store/artisans/{self.slug}.{ext}"
            if find(rel):
                return static(rel)
        return ""


class Product(models.Model):
    category = models.ForeignKey(Category, on_delete=models.CASCADE, related_name='products', verbose_name="Category")
    artisan = models.ForeignKey(Artisan, on_delete=models.CASCADE, related_name='products', verbose_name="Artisan")
    name = models.CharField(max_length=200, verbose_name="Product Name")
    slug = models.SlugField(max_length=200, unique=True)
    description = models.TextField(blank=True, verbose_name="Description")
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Price (AZN)")
    image = models.ImageField(upload_to='products/%Y/%m/%d', blank=True, verbose_name="Image")
    is_available = models.BooleanField(default=True, verbose_name="Is Available")
    created = models.DateTimeField(auto_now_add=True, verbose_name="Date Added")
    # Legacy stock field — kept as fallback; manage stock via ProductVariant
    stock = models.PositiveIntegerField(default=1, verbose_name='Stock Quantity')
    # Personal engraving is only offered where it is physically possible
    is_engravable = models.BooleanField(
        default=False, verbose_name='Engraving Available',
        help_text='Offer personal engraving/monogram for this piece',
    )
    # Which set of sizes this product offers. 'auto' = infer from the category
    # (same logic the storefront uses), or pin a specific set explicitly.
    size_type = models.CharField(
        max_length=20,
        choices=SIZE_TYPE_CHOICES,
        default='auto',
        verbose_name='Size type',
        help_text='Sizes are auto-created from this on save. "Auto" reads the category.',
    )

    class Meta:
        verbose_name = "Product"
        verbose_name_plural = "Products"
        ordering = ('-created',)

    def __str__(self):
        return self.name

    def get_absolute_url(self):
        from django.urls import reverse
        return reverse('store:product_detail', args=[self.id, self.slug])

    @property
    def available_stock(self):
        """
        Real sellable stock: the sum of variant stocks when variants exist,
        otherwise the legacy per-product stock field.
        """
        variant_total = self.variants.aggregate(total=models.Sum('stock'))['total']
        if variant_total is not None:
            return variant_total
        return self.stock

    def sellable_stock(self, size='Standard'):
        """
        Stock available for a specific size.
        If the product has variants, a size without its own variant row is
        NOT sellable (returns 0) — no silent fallback to the legacy field.
        The legacy product.stock is used only for products without variants.
        """
        variants = {v.size: v.stock for v in self.variants.all()}
        if variants:
            return variants.get(size, 0)
        return self.stock

    @property
    def is_sold_out(self):
        """True when nothing is sellable in any size. Iterates variants via
        .all() so a prefetch_related('variants') queryset pays no extra query.
        """
        variants = self.variants.all()
        if variants:
            return sum(v.stock for v in variants) <= 0
        return self.stock <= 0

    def resolved_size_type(self):
        """The effective size type: explicit choice, or inferred from category."""
        if self.size_type and self.size_type != 'auto':
            return self.size_type
        return infer_size_type(self.category)

    def size_choices(self):
        """(value, label) pairs the storefront should offer for this product."""
        return size_choices_for(self.resolved_size_type())

    def offered_sizes(self):
        """
        (value, label) pairs for the size picker. When variants exist they are
        the source of truth, so a customer never sees "In stock" next to a list
        of sizes that hold none. In-stock sizes come first (and so preselected).
        """
        labels = dict(self.size_choices())
        variants = list(self.variants.all())
        if not variants:
            return self.size_choices()
        order = {v: i for i, v in enumerate(
            list(labels) + [value for value, _ in ProductVariant.SIZE_CHOICES]
        )}
        variants.sort(key=lambda v: (v.stock <= 0, order.get(v.size, 0), v.size))
        return [(v.size, labels.get(v.size, v.size)) for v in variants]

    def generate_variants(self):
        """
        Create any missing ProductVariant rows for this product's size set.
        Never overwrites the stock of rows that already exist, and does nothing
        for no-size ('standard') products so they keep using the legacy field.
        Returns the number of rows created.
        """
        if self.resolved_size_type() == 'standard':
            return 0
        created = 0
        for value, _label in self.size_choices():
            _, was_created = self.variants.get_or_create(
                size=value, defaults={'stock': 0}
            )
            if was_created:
                created += 1
        return created

    @property
    def media_images(self):
        """Ordered images for the storefront gallery: the cover image first,
        then any additional gallery photos in their display order.

        Each entry is a small dict so templates can read ``img.url`` / ``img.alt``
        uniformly whether it came from the cover field or a ProductImage row.
        Returns an empty list when the product has no imagery at all.
        """
        out = []
        if self.image:
            out.append({'url': self.image.url, 'alt': self.name})
        for extra in self.gallery.all():
            if extra.image:
                out.append({'url': extra.image.url, 'alt': extra.alt_text or self.name})
        return out


class ProductImage(models.Model):
    """An additional photo for a product's detail-page gallery.

    The product's own ``image`` stays the cover/first slide; these rows are the
    extra angles. There is no fixed limit — the gallery on the storefront grows
    to however many photos exist, and stays hidden when there is only the cover.
    """
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='gallery',
        verbose_name='Product',
    )
    image = models.ImageField(
        upload_to='products/gallery/%Y/%m/%d',
        verbose_name='Image',
    )
    alt_text = models.CharField(
        max_length=200, blank=True, verbose_name='Alt text',
        help_text='Optional. Describes the photo for accessibility/SEO; '
                  'falls back to the product name.',
    )
    display_order = models.PositiveIntegerField(
        default=0, verbose_name='Display order',
        help_text='Lower numbers appear first in the gallery.',
    )

    class Meta:
        ordering = ['display_order', 'id']
        verbose_name = 'Product Image'
        verbose_name_plural = 'Product Images'

    def __str__(self):
        return f'Image #{self.pk} for {self.product.name}'


class ProductVariant(models.Model):
    # Must cover every size the cart form can offer
    # (letter sizes, shoe 39–45, ring 15–22, hat 55–61 cm, belt 85–105 cm)
    SIZE_CHOICES = (
        [('Standard', 'Standard')]
        + [(s, s) for s in ('XS', 'S', 'M', 'L', 'XL', 'XXL')]
        + [(str(i), f'Shoe/Ring {i}') for i in range(15, 23)]
        + [(str(i), f'Size {i}') for i in range(39, 46)]
        + [(str(i), f'{i} cm') for i in range(55, 62)]
        + [(str(i), f'{i} cm') for i in range(85, 110, 5)]
    )
    product = models.ForeignKey(
        Product,
        on_delete=models.CASCADE,
        related_name='variants',
        verbose_name='Product',
    )
    size = models.CharField(
        max_length=20,
        choices=SIZE_CHOICES,
        default='Standard',
        verbose_name='Size',
    )
    stock = models.PositiveIntegerField(default=0, verbose_name='Stock')

    class Meta:
        unique_together = ('product', 'size')
        verbose_name = 'Product Variant'
        verbose_name_plural = 'Product Variants'

    def __str__(self):
        return f'{self.product.name} - {self.size} (stock: {self.stock})'


class Newsletter(models.Model):
    email = models.EmailField(unique=True)
    subscribed_at = models.DateTimeField(auto_now_add=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ['-subscribed_at']

    def __str__(self):
        return self.email


class Review(models.Model):
    product = models.ForeignKey(Product, related_name='reviews', on_delete=models.CASCADE)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE)
    content = models.TextField(verbose_name="Review text")
    rating = models.IntegerField(choices=[(i, i) for i in range(1, 6)], default=5)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']

    def __str__(self):
        return f'Review by {self.user.username} on {self.product.name}'


class StockAlert(models.Model):
    """'Notify me' request: email the customer when the product is back in stock."""
    product = models.ForeignKey(Product, related_name='stock_alerts', on_delete=models.CASCADE)
    email = models.EmailField()
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    created_at = models.DateTimeField(auto_now_add=True)
    notified = models.BooleanField(default=False)

    class Meta:
        unique_together = ('product', 'email')
        ordering = ['-created_at']
        verbose_name = 'Stock Alert'
        verbose_name_plural = 'Stock Alerts'

    def __str__(self):
        return f'{self.email} -> {self.product.name}'


class Favorite(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name='favorites')
    product = models.ForeignKey(Product, on_delete=models.CASCADE, related_name='favorited_by')
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = ('user', 'product')
        ordering = ['-created_at']

    def __str__(self):
        return f"{self.user.username} - {self.product.name}"


class TryOnRequest(models.Model):
    """One virtual try-on attempt: a customer photo + the generated result."""
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('done', 'Done'),
        ('failed', 'Failed'),
    ]
    product = models.ForeignKey(
        Product, related_name='tryon_requests', on_delete=models.CASCADE,
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL,
    )
    person_image = models.ImageField(upload_to='tryon/person/%Y/%m/%d')
    result_image = models.ImageField(upload_to='tryon/result/%Y/%m/%d', blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    backend = models.CharField(max_length=20, blank=True, help_text='Engine used (mock/replicate/fashn)')
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = 'Try-On Request'
        verbose_name_plural = 'Try-On Requests'

    def __str__(self):
        return f'Try-on #{self.pk} — {self.product.name} ({self.status})'


class MannequinTryOn(models.Model):
    """Cached try-on of a product on a fixed studio mannequin/model.

    Because the model is fixed, the result is generated once per
    (product, mannequin) pair and then served to every visitor — so even a
    paid AI engine costs a single generation per product, not per page view.
    """
    STATUS_CHOICES = TryOnRequest.STATUS_CHOICES

    product = models.ForeignKey(
        Product, related_name='mannequin_tryons', on_delete=models.CASCADE,
    )
    # Mannequin/typаж key, e.g. 'fair' / 'olive' / 'deep' (see store.tryon.MANNEQUINS).
    mannequin = models.CharField(max_length=32)
    result_image = models.ImageField(upload_to='tryon/mannequin/%Y/%m/%d', blank=True)
    status = models.CharField(max_length=10, choices=STATUS_CHOICES, default='pending')
    backend = models.CharField(max_length=20, blank=True, help_text='Engine used (mock/replicate/fashn)')
    error = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-updated_at']
        unique_together = ('product', 'mannequin')
        verbose_name = 'Mannequin Try-On'
        verbose_name_plural = 'Mannequin Try-Ons'

    def __str__(self):
        return f'Mannequin try-on — {self.product.name} / {self.mannequin} ({self.status})'
