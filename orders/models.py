from django.db import models
from store.models import Product
from django.contrib.auth.models import User


class Order(models.Model):
    STATUS_CHOICES = [
        ('pending', 'Awaiting Payment'),
        ('confirmed', 'Confirmed'),
        ('crafting', 'In the Atelier'),
        ('shipped', 'Shipped'),
        ('delivered', 'Delivered'),
    ]
    # Maps status -> progress stage for the tracking timeline (0..4)
    STATUS_STAGE = {
        'pending': 0,
        'confirmed': 1,
        'crafting': 2,
        'shipped': 3,
        'delivered': 4,
    }

    user = models.ForeignKey(User, on_delete=models.SET_NULL, related_name='orders', null=True, blank=True)
    first_name = models.CharField(max_length=50, verbose_name="First Name")
    last_name = models.CharField(max_length=50, verbose_name="Last Name")
    email = models.EmailField(verbose_name="Email")
    city = models.CharField(max_length=100, verbose_name="City (e.g. Baku)")
    address = models.CharField(max_length=250, verbose_name="Full Address")
    created = models.DateTimeField(auto_now_add=True, verbose_name="Created At")
    updated = models.DateTimeField(auto_now=True, verbose_name="Updated At")
    paid = models.BooleanField(default=False, verbose_name="Is Paid")
    invoice_sent = models.BooleanField(default=False, verbose_name="Invoice Emailed")
    status = models.CharField(
        max_length=20, choices=STATUS_CHOICES, default='pending',
        verbose_name="Fulfilment Status",
    )
    tracking_number = models.CharField(
        max_length=100, blank=True, verbose_name="Tracking Number",
        help_text="Courier tracking code, shown to the customer once shipped",
    )
    delivered_at = models.DateTimeField(
        null=True, blank=True, verbose_name="Delivered At",
        help_text="Set automatically when status becomes Delivered",
    )
    care_email_sent = models.BooleanField(
        default=False, verbose_name="Care Email Sent",
        help_text="Leather-care follow-up sent a week after delivery",
    )

    class Meta:
        ordering = ('-created',)
        verbose_name = "Order"
        verbose_name_plural = "Orders"

    def save(self, *args, **kwargs):
        # Stamp the delivery moment the first time status becomes 'delivered'
        if self.status == 'delivered' and self.delivered_at is None:
            from django.utils import timezone
            self.delivered_at = timezone.now()
            update_fields = kwargs.get('update_fields')
            if update_fields is not None:
                kwargs['update_fields'] = set(update_fields) | {'delivered_at'}
        super().save(*args, **kwargs)

    def __str__(self):
        return f"Order {self.id}"

    # Delivery: 15 AZN for orders under the free-delivery threshold
    FREE_DELIVERY_THRESHOLD = 500
    DELIVERY_FEE = 15

    def get_total_cost(self):
        return sum(item.get_cost() for item in self.items.all())

    def get_delivery_fee(self):
        if self.get_total_cost() >= self.FREE_DELIVERY_THRESHOLD:
            return 0
        return self.DELIVERY_FEE

    def get_total_with_delivery(self):
        return self.get_total_cost() + self.get_delivery_fee()

    @property
    def ship_stage(self):
        """Real fulfilment progress (0..4) driven by the status field."""
        if not self.paid:
            return 0
        # A paid order is at least 'confirmed' even if status wasn't updated yet
        return max(1, self.STATUS_STAGE.get(self.status, 1))


class OrderItem(models.Model):
    order = models.ForeignKey(Order, related_name='items', on_delete=models.CASCADE)
    product = models.ForeignKey(
        Product,
        related_name='order_items',
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    size = models.CharField(max_length=20, default="Standard", verbose_name="Size")
    engraving = models.CharField(
        max_length=15, blank=True, verbose_name="Engraving",
        help_text="Personal engraving text (fee already included in price)",
    )
    price = models.DecimalField(max_digits=10, decimal_places=2, verbose_name="Price at Purchase")
    quantity = models.PositiveIntegerField(default=1, verbose_name="Quantity")

    def __str__(self):
        return str(self.id)

    def get_cost(self):
        return self.price * self.quantity


class SalesStatistic(Order):
    class Meta:
        proxy = True 
        verbose_name = 'Sales Statistic'
        verbose_name_plural = 'Sales Statistics'