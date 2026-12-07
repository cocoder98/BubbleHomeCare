from django.db import models


class Service(models.Model):
    code = models.CharField(max_length=40, unique=True)
    name = models.CharField(max_length=80)
    base_price = models.PositiveIntegerField(null=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "services"


class Booking(models.Model):
    receipt_no = models.CharField(max_length=40, unique=True)
    customer_name = models.CharField(max_length=100)
    customer_phone = models.CharField(max_length=20)
    visit_address = models.CharField(max_length=300)
    preferred_visit_at = models.DateTimeField()
    confirmed_visit_at = models.DateTimeField(null=True)
    customer_note = models.TextField(null=True)
    status = models.CharField(max_length=32)
    created_at = models.DateTimeField()
    idempotency_key = models.CharField(max_length=64, unique=True)
    request_fingerprint = models.CharField(max_length=64)

    class Meta:
        db_table = "bookings"


class BookingItem(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT, related_name="items")
    service = models.ForeignKey(Service, on_delete=models.PROTECT)
    quantity = models.PositiveIntegerField()

    class Meta:
        db_table = "booking_items"
        constraints = [
            models.UniqueConstraint(fields=["booking", "service"], name="unique_booking_service"),
            models.CheckConstraint(condition=models.Q(quantity__gt=0), name="positive_booking_quantity"),
        ]


class BookingItemPhoto(models.Model):
    booking_item = models.ForeignKey(BookingItem, on_delete=models.PROTECT)
    storage_key = models.CharField(max_length=255, unique=True)
    content_type = models.CharField(max_length=80)
    file_size_bytes = models.PositiveIntegerField()
    created_at = models.DateTimeField()

    class Meta:
        db_table = "booking_item_photos"
        constraints = [
            models.CheckConstraint(condition=models.Q(file_size_bytes__gt=0), name="positive_photo_size"),
        ]


class BookingStatusHistory(models.Model):
    booking = models.ForeignKey(Booking, on_delete=models.PROTECT)
    previous_status = models.CharField(max_length=32, null=True)
    new_status = models.CharField(max_length=32)
    changed_at = models.DateTimeField()

    class Meta:
        db_table = "booking_status_history"
