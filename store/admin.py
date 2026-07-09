from django.contrib import admin
from django.utils.html import format_html
from .models import (
    Category, Artisan, Product, ProductVariant, ProductImage, Newsletter,
    Review, Favorite, StockAlert, TryOnRequest, MannequinTryOn,
)
from .tryon import get_or_create_mannequin_tryon


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 0
    fields = ['size', 'stock']


class ProductImageInline(admin.TabularInline):
    """Manage a product's gallery photos right on the product page.

    Add as many rows as you like — the storefront gallery sizes itself to the
    number of photos. Leave it empty to keep just the cover image (no gallery).
    """
    model = ProductImage
    extra = 1
    fields = ['thumb', 'image', 'alt_text', 'display_order']
    readonly_fields = ['thumb']
    ordering = ['display_order', 'id']

    @admin.display(description='Preview')
    def thumb(self, obj):
        if obj and obj.image:
            return format_html(
                '<img src="{}" style="width:54px;height:54px;border-radius:4px;'
                'object-fit:cover;border:1px solid #eaddcf;" />',
                obj.image.url,
            )
        return '—'


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display = ['name', 'parent', 'slug']
    prepopulated_fields = {'slug': ('name',)}
    list_filter = ['parent']
    search_fields = ['name']
    autocomplete_fields = ['parent']


@admin.register(Artisan)
class ArtisanAdmin(admin.ModelAdmin):
    list_display = ['get_thumb', 'name', 'title', 'region', 'is_partner', 'display_order']
    list_display_links = ['name']
    list_editable = ['display_order', 'is_partner']
    search_fields = ['name', 'region', 'title']
    list_filter = ['is_partner', 'region']
    prepopulated_fields = {'slug': ('name',)}
    fieldsets = (
        ('Identity', {
            'fields': ('name', 'title', 'region', 'slug', 'image'),
        }),
        ('Storytelling', {
            'fields': ('description',),
        }),
        ('Placement', {
            'fields': ('is_partner', 'display_order'),
            'description': "Tick 'Curated Partner' for external brands (e.g. Hettabretz). "
                           "Display order controls the sequence on the Maison page.",
        }),
    )

    @admin.display(description='Photo')
    def get_thumb(self, obj):
        if obj.image:
            return format_html(
                '<img src="{}" style="width:38px;height:38px;border-radius:50%;object-fit:cover;" />',
                obj.image.url,
            )
        return '—'


@admin.register(Product)
class ProductAdmin(admin.ModelAdmin):
    list_display = ['get_image', 'name', 'price', 'total_stock', 'size_type', 'is_available', 'is_engravable', 'category', 'artisan']
    list_display_links = ['name']
    list_filter = ['is_available', 'is_engravable', 'size_type', 'category', 'artisan', 'created']
    list_editable = ['price', 'size_type', 'is_available', 'is_engravable']
    prepopulated_fields = {'slug': ('name',)}
    search_fields = ['name', 'description']
    readonly_fields = ['created']
    inlines = [ProductImageInline, ProductVariantInline]
    date_hierarchy = 'created'
    list_per_page = 20

    fieldsets = (
        ('Main info', {
            'fields': ('name', 'slug', 'image', 'category', 'artisan', 'description'),
            'description': (
                'The "Image" above is the cover (first photo shown). Add more angles '
                'in "Product Images" below — the detail page builds a zoomable gallery '
                'from them automatically. With only the cover, no gallery is shown.'
            ),
        }),
        ('Pricing & stock', {
            'fields': ('price', 'size_type', 'stock', 'is_available', 'is_engravable'),
            'description': (
                'Pick a Size type and save — the matching size rows are created '
                'automatically in Product Variants below. Set per-size stock there. '
                'Total stock is computed from the variants; the legacy "Stock '
                'Quantity" field is only used for products with no sizes.'
            ),
        }),
        ('System', {
            'fields': ('created',),
            'classes': ('collapse',)
        }),
    )

    @admin.display(description='Total stock')
    def total_stock(self, obj):
        return obj.available_stock

    def get_readonly_fields(self, request, obj=None):
        ro = list(self.readonly_fields)
        # When a product has per-size variants, the total is derived from them,
        # so the legacy field must not be hand-edited.
        if obj and obj.variants.exists():
            ro.append('stock')
        return ro

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        product = form.instance
        # Auto-fill size rows only when the product has none yet, so we never
        # resurrect a variant the user deliberately deleted.
        if not product.variants.exists():
            product.generate_variants()

    def get_image(self, obj):
        if hasattr(obj, 'image') and obj.image:
            return format_html(
                '<img src="{}" style="width:40px;height:40px;border-radius:4px;object-fit:cover;" />',
                obj.image.url,
            )
        return '-'
    get_image.short_description = 'Photo'

    actions = ['make_available', 'make_unavailable', 'generate_size_variants']

    @admin.action(description='Make selected available')
    def make_available(self, request, queryset):
        updated = queryset.update(is_available=True)
        self.message_user(request, f'{updated} products updated.')

    @admin.action(description='Make selected unavailable')
    def make_unavailable(self, request, queryset):
        updated = queryset.update(is_available=False)
        self.message_user(request, f'{updated} products hidden.')

    @admin.action(description='Create missing size variants (from size type)')
    def generate_size_variants(self, request, queryset):
        created = sum(product.generate_variants() for product in queryset)
        self.message_user(request, f'{created} size variant row(s) created.')


@admin.register(Newsletter)
class NewsletterAdmin(admin.ModelAdmin):
    list_display = ('email', 'subscribed_at', 'is_active')
    list_filter = ('is_active', 'subscribed_at')
    search_fields = ('email',)
    readonly_fields = ('subscribed_at',)
    actions = ['mark_inactive', 'mark_active']

    def mark_inactive(self, request, queryset):
        queryset.update(is_active=False)
    mark_inactive.short_description = 'Unsubscribe selected'

    def mark_active(self, request, queryset):
        queryset.update(is_active=True)
    mark_active.short_description = 'Subscribe selected'


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['product', 'user', 'rating', 'short_content', 'created_at']
    list_filter = ['rating', 'created_at']
    search_fields = ['product__name', 'user__username', 'content']
    raw_id_fields = ['product', 'user']
    readonly_fields = ['created_at']

    @admin.display(description='Review')
    def short_content(self, obj):
        return (obj.content[:60] + '...') if len(obj.content) > 60 else obj.content


@admin.register(StockAlert)
class StockAlertAdmin(admin.ModelAdmin):
    list_display = ['email', 'product', 'notified', 'created_at']
    list_filter = ['notified', 'created_at']
    search_fields = ['email', 'product__name']
    raw_id_fields = ['product', 'user']
    readonly_fields = ['created_at']


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display = ['user', 'product', 'created_at']
    search_fields = ['user__username', 'product__name']
    raw_id_fields = ['user', 'product']
    readonly_fields = ['created_at']


@admin.register(TryOnRequest)
class TryOnRequestAdmin(admin.ModelAdmin):
    list_display = ['id', 'product', 'user', 'status', 'backend', 'created_at']
    list_filter = ['status', 'backend', 'created_at']
    search_fields = ['product__name', 'user__username']
    raw_id_fields = ['product', 'user']
    readonly_fields = ['product', 'user', 'person_image', 'result_image', 'status', 'backend', 'error', 'created_at']


@admin.register(MannequinTryOn)
class MannequinTryOnAdmin(admin.ModelAdmin):
    list_display = ['id', 'product', 'mannequin', 'status', 'backend', 'updated_at']
    list_filter = ['status', 'mannequin', 'backend', 'updated_at']
    search_fields = ['product__name']
    raw_id_fields = ['product']
    readonly_fields = ['result_image', 'status', 'backend', 'error', 'created_at', 'updated_at', 'preview']
    actions = ['regenerate']

    @admin.display(description='Preview')
    def preview(self, obj):
        if obj.result_image:
            return format_html('<img src="{}" style="max-height:320px;border:1px solid #eaddcf;">', obj.result_image.url)
        return '—'

    @admin.action(description='Regenerate selected on-model previews')
    def regenerate(self, request, queryset):
        done = 0
        for row in queryset.select_related('product'):
            get_or_create_mannequin_tryon(row.product, row.mannequin, regenerate=True)
            done += 1
        self.message_user(request, f'Regenerated {done} preview(s).')
