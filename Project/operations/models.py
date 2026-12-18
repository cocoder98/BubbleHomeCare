from django.conf import settings
from django.db import models
from uuid import uuid4


class ChatServiceGuide(models.Model):
    service = models.OneToOneField("bookings.Service", on_delete=models.CASCADE)
    scope = models.TextField(max_length=1000)
    preparation = models.TextField(max_length=1000)
    reference_price = models.TextField(max_length=1000, blank=True)
    starting_price = models.PositiveIntegerField(null=True, blank=True)
    starting_price_condition = models.CharField(max_length=100, blank=True)
    price_variants = models.JSONField(default=list, blank=True)


class ChatFAQ(models.Model):
    question = models.CharField(max_length=200)
    alternatives = models.TextField(max_length=1000, blank=True)
    answer = models.TextField(max_length=2000)
    is_published = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)


class ChatConversation(models.Model):
    token = models.UUIDField(default=uuid4, unique=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)


class ChatQuestion(models.Model):
    class Result(models.TextChoices):
        ANSWERED = "answered", "답변 완료"
        UNANSWERED = "unanswered", "등록 정보 없음"

    request_id = models.UUIDField(unique=True)
    conversation = models.ForeignKey(ChatConversation, null=True, on_delete=models.PROTECT, related_name="questions")
    question = models.CharField(max_length=500)
    topic = models.CharField(max_length=20)
    result = models.CharField(max_length=12, choices=Result.choices)
    reply = models.JSONField(default=dict)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)


class ChecklistItem(models.Model):
    code = models.SlugField(max_length=40, unique=True)
    label = models.CharField(max_length=120)
    position = models.PositiveSmallIntegerField()
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = 'checklist_items'
        ordering = ['position', 'pk']


class Consultation(models.Model):
    customer_name = models.CharField(blank=True, max_length=100)
    customer_phone = models.CharField(blank=True, max_length=20)
    notes = models.TextField()
    created_at = models.DateTimeField()
    booking = models.ForeignKey(blank=True, null=True, on_delete=models.PROTECT, to='bookings.booking')
    recorded_by = models.ForeignKey(on_delete=models.PROTECT, to=settings.AUTH_USER_MODEL)

    class Meta:
        db_table = 'consultations'


class ConsultationRecording(models.Model):
    storage_key = models.CharField(max_length=255, unique=True)
    content_type = models.CharField(max_length=80)
    file_size_bytes = models.PositiveIntegerField()
    uploaded_at = models.DateTimeField()
    consultation = models.ForeignKey(on_delete=models.PROTECT, related_name='recordings', to='operations.consultation')

    class Meta:
        db_table = 'consultation_recordings'
        constraints = [
            models.CheckConstraint(condition=models.Q(('file_size_bytes__gt', 0)), name='positive_consultation_recording_size'),
        ]


class ConsultationAnalysis(models.Model):
    transcript = models.TextField(blank=True)
    summary = models.TextField(blank=True)
    reviewed_at = models.DateTimeField(blank=True, null=True)
    reviewed_by = models.ForeignKey(blank=True, null=True, on_delete=models.PROTECT, to=settings.AUTH_USER_MODEL)
    recording = models.OneToOneField(on_delete=models.PROTECT, related_name='analysis', to='operations.consultationrecording')

    class Meta:
        db_table = 'consultation_analyses'
        constraints = [
            models.CheckConstraint(condition=models.Q(models.Q(('reviewed_at__isnull', True), ('reviewed_by__isnull', True)), models.Q(('reviewed_at__isnull', False), ('reviewed_by__isnull', False)), _connector='OR'), name='analysis_review_has_reviewer_and_date'),
        ]


class JobReport(models.Model):
    public_notes = models.TextField(blank=True)
    revision = models.PositiveIntegerField(default=0)
    outcome = models.CharField(max_length=16, blank=True)
    started_at = models.DateTimeField()
    completed_at = models.DateTimeField(blank=True, null=True)
    notes = models.TextField(blank=True)
    booking = models.OneToOneField(on_delete=models.PROTECT, related_name='job_report', to='bookings.booking')
    technician = models.ForeignKey(on_delete=models.PROTECT, to='operations.technician')

    class Meta:
        db_table = 'job_reports'
        constraints = [
            models.CheckConstraint(condition=models.Q(('completed_at__isnull', True), ('completed_at__gte', models.F('started_at')), _connector='OR'), name='job_completion_after_start'),
        ]


class JobTarget(models.Model):
    report = models.ForeignKey(JobReport, on_delete=models.PROTECT, related_name="targets")
    booking_item = models.OneToOneField("bookings.BookingItem", on_delete=models.PROTECT)
    checklist = models.JSONField(default=list)
    outcome = models.CharField(max_length=16, blank=True)
    notes = models.TextField(blank=True)

    class Meta:
        db_table = "job_targets"


class JobPhoto(models.Model):
    is_public = models.BooleanField(default=False)
    target = models.ForeignKey(JobTarget, on_delete=models.PROTECT, null=True, related_name="photos")
    digest = models.CharField(max_length=64, blank=True)
    stage = models.CharField(choices=[('BEFORE', '작업 전'), ('AFTER', '작업 후')], max_length=6)
    storage_key = models.CharField(max_length=255, unique=True)
    content_type = models.CharField(max_length=80)
    file_size_bytes = models.PositiveIntegerField()
    created_at = models.DateTimeField()
    report = models.ForeignKey(on_delete=models.PROTECT, related_name='photos', to='operations.jobreport')

    class Meta:
        db_table = 'job_photos'
        constraints = [
            models.CheckConstraint(condition=models.Q(('file_size_bytes__gt', 0)), name='positive_job_photo_size'),
            models.CheckConstraint(condition=models.Q(('stage__in', ['BEFORE', 'AFTER'])), name='valid_job_photo_stage'),
        ]


class JobChecklistEntry(models.Model):
    checked_at = models.DateTimeField()
    item = models.ForeignKey(on_delete=models.PROTECT, to='operations.checklistitem')
    report = models.ForeignKey(on_delete=models.PROTECT, related_name='checklist_entries', to='operations.jobreport')

    class Meta:
        db_table = 'job_checklist_entries'
        constraints = [
            models.UniqueConstraint(fields=('report', 'item'), name='unique_job_checklist_entry'),
        ]


class Payment(models.Model):
    method = models.CharField(choices=[('CARD', '현장 카드'), ('TRANSFER', '계좌이체'), ('ONLINE', '온라인 PG')], max_length=8)
    amount = models.PositiveIntegerField()
    paid_at = models.DateTimeField()
    booking = models.OneToOneField(on_delete=models.PROTECT, related_name='payment', to='bookings.booking')
    recorded_by = models.ForeignKey(on_delete=models.PROTECT, to=settings.AUTH_USER_MODEL)

    class Meta:
        db_table = 'payments'
        constraints = [
            models.CheckConstraint(condition=models.Q(('method__in', ['CARD', 'TRANSFER', 'ONLINE'])), name='valid_payment_method'),
        ]


class PaymentRefund(models.Model):
    refunded_at = models.DateTimeField()
    reason = models.TextField(blank=True)
    payment = models.OneToOneField(on_delete=models.PROTECT, related_name='refund', to='operations.payment')
    recorded_by = models.ForeignKey(on_delete=models.PROTECT, to=settings.AUTH_USER_MODEL)

    class Meta:
        db_table = 'payment_refunds'


class ProductModel(models.Model):
    manufacturer = models.CharField(max_length=100)
    model_name = models.CharField(max_length=100)
    price_override = models.PositiveIntegerField(blank=True, null=True)
    is_active = models.BooleanField(default=True)
    service = models.ForeignKey(on_delete=models.PROTECT, to='bookings.service')

    class Meta:
        db_table = 'product_models'
        constraints = [
            models.UniqueConstraint(fields=('service', 'manufacturer', 'model_name'), name='unique_service_product_model'),
        ]


class ProductManual(models.Model):
    title = models.CharField(max_length=150)
    instructions = models.TextField()
    product_model = models.ForeignKey(on_delete=models.PROTECT, related_name='manuals', to='operations.productmodel')

    class Meta:
        db_table = 'product_manuals'


class Quote(models.Model):
    amount = models.PositiveIntegerField()
    confirmed_at = models.DateTimeField()
    booking = models.OneToOneField(on_delete=models.PROTECT, related_name='quote', to='bookings.booking')
    confirmed_by = models.ForeignKey(on_delete=models.PROTECT, to=settings.AUTH_USER_MODEL)

    class Meta:
        db_table = 'booking_quotes'


class BillingEntry(models.Model):
    booking = models.ForeignKey("bookings.Booking", related_name="billing_entries", on_delete=models.PROTECT)
    kind = models.CharField(max_length=8, choices=[("QUOTE", "견적"), ("PAY", "수납"), ("REFUND", "환불")])
    amount = models.PositiveIntegerField()
    method = models.CharField(max_length=8, blank=True)
    details = models.JSONField(default=dict)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    actor_label = models.CharField(max_length=120)
    created_at = models.DateTimeField()
    request_key = models.CharField(max_length=64)
    fingerprint = models.CharField(max_length=64)

    class Meta:
        db_table = "billing_entries"
        constraints = [
            models.UniqueConstraint(fields=["booking", "request_key"], name="unique_booking_billing_request"),
            models.CheckConstraint(condition=models.Q(amount__gt=0), name="billing_positive_amount"),
        ]


class StaffPreference(models.Model):
    status_notifications = models.BooleanField(default=False)
    account = models.OneToOneField(on_delete=models.PROTECT, to=settings.AUTH_USER_MODEL)

    class Meta:
        db_table = 'staff_preferences'


class Technician(models.Model):
    display_name = models.CharField(max_length=100)
    is_available = models.BooleanField(default=True)
    account = models.OneToOneField(on_delete=models.PROTECT, to=settings.AUTH_USER_MODEL)
    services = models.ManyToManyField(through='operations.TechnicianService', to='bookings.service')

    class Meta:
        db_table = 'technicians'


class TechnicianService(models.Model):
    service = models.ForeignKey(on_delete=models.PROTECT, to='bookings.service')
    technician = models.ForeignKey(on_delete=models.PROTECT, to='operations.technician')

    class Meta:
        db_table = 'technician_services'
        constraints = [
            models.UniqueConstraint(fields=('technician', 'service'), name='unique_technician_service'),
        ]


class DispatchTeam(models.Model):
    code = models.SlugField(max_length=20, unique=True)
    name = models.CharField(max_length=80)
    map_color = models.CharField(max_length=7)
    is_active = models.BooleanField(default=True)
    is_default = models.BooleanField(default=True, db_default=True)

    class Meta:
        db_table = 'dispatch_teams'


class TeamMembership(models.Model):
    team = models.ForeignKey(DispatchTeam, on_delete=models.PROTECT, related_name='memberships')
    technician = models.ForeignKey(Technician, on_delete=models.PROTECT, related_name='memberships')
    starts_on = models.DateField()
    ends_on = models.DateField(null=True, blank=True)

    class Meta:
        db_table = 'team_memberships'
        constraints = [
            models.UniqueConstraint(fields=('technician', 'starts_on'), name='unique_technician_membership_start'),
            models.CheckConstraint(
                condition=models.Q(ends_on__isnull=True) | models.Q(ends_on__gte=models.F('starts_on')),
                name='team_membership_valid_dates',
            ),
        ]


class DispatchDay(models.Model):
    visit_date = models.DateField(unique=True)
    revision = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = 'dispatch_days'


class DispatchDayTeam(models.Model):
    day = models.ForeignKey(DispatchDay, on_delete=models.CASCADE, related_name='teams')
    team = models.ForeignKey(DispatchTeam, on_delete=models.PROTECT)
    members = models.ManyToManyField(Technician, blank=True, db_table='dispatch_day_team_members')

    class Meta:
        db_table = 'dispatch_day_teams'
        constraints = [
            models.UniqueConstraint(fields=('day', 'team'), name='unique_dispatch_day_team'),
        ]


class BookingVisitLocation(models.Model):
    booking = models.OneToOneField('bookings.Booking', on_delete=models.PROTECT, related_name='visit_location')
    latitude = models.DecimalField(max_digits=8, decimal_places=6)
    longitude = models.DecimalField(max_digits=9, decimal_places=6)

    class Meta:
        db_table = 'booking_visit_locations'
        constraints = [
            models.CheckConstraint(
                condition=models.Q(latitude__range=(-90, 90), longitude__range=(-180, 180)),
                name='valid_booking_visit_coordinates',
            ),
        ]


class VisitRoute(models.Model):
    visit_date = models.DateField()
    team = models.ForeignKey(DispatchTeam, on_delete=models.PROTECT, null=True, blank=True)
    # Preserve assignments made under the previous technician-based schema.
    technician = models.ForeignKey(Technician, on_delete=models.PROTECT, null=True, blank=True)

    class Meta:
        db_table = 'visit_routes'
        constraints = [
            models.UniqueConstraint(fields=('technician', 'visit_date'), name='unique_technician_route_date'),
            models.UniqueConstraint(fields=('team', 'visit_date'), name='unique_team_route_date'),
            models.CheckConstraint(
                condition=(
                    models.Q(team__isnull=False, technician__isnull=True)
                    | models.Q(team__isnull=True, technician__isnull=False)
                ),
                name='visit_route_has_one_owner',
            ),
        ]


class VisitAssignment(models.Model):
    stop_number = models.PositiveSmallIntegerField(null=True, blank=True)
    assigned_at = models.DateTimeField()
    booking = models.OneToOneField(on_delete=models.PROTECT, related_name='assignment', to='bookings.booking')
    route = models.ForeignKey(on_delete=models.PROTECT, related_name='stops', to='operations.visitroute')

    class Meta:
        db_table = 'visit_assignments'
        constraints = [
            models.UniqueConstraint(fields=('route', 'stop_number'), name='unique_route_stop'),
            models.CheckConstraint(condition=models.Q(('stop_number__gt', 0)), name='positive_route_stop'),
        ]


class VisitAssignmentHistory(models.Model):
    booking = models.ForeignKey('bookings.Booking', on_delete=models.PROTECT, related_name='assignment_history')
    previous_route = models.ForeignKey(VisitRoute, on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    new_route = models.ForeignKey(VisitRoute, on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    previous_stop_number = models.PositiveSmallIntegerField(null=True, blank=True)
    new_stop_number = models.PositiveSmallIntegerField(null=True, blank=True)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    changed_at = models.DateTimeField()

    class Meta:
        db_table = 'visit_assignment_history'
        ordering = ['changed_at', 'pk']


class WorkCase(models.Model):
    report = models.OneToOneField(JobReport, on_delete=models.PROTECT, related_name='work_case')
    service = models.ForeignKey('bookings.Service', on_delete=models.PROTECT)
    title = models.CharField(max_length=150)
    description = models.TextField(blank=True)
    before_image_key = models.CharField(max_length=255)
    after_image_key = models.CharField(max_length=255)
    approved_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True)
    approved_at = models.DateTimeField(null=True, blank=True)
    published_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = 'work_cases'
        constraints = [
            models.CheckConstraint(
                condition=(
                    models.Q(approved_by__isnull=True, approved_at__isnull=True)
                    | models.Q(approved_by__isnull=False, approved_at__isnull=False)
                ),
                name='work_case_approval_has_actor_and_date',
            ),
            models.CheckConstraint(
                condition=(
                    models.Q(published_at__isnull=True)
                    | models.Q(approved_at__isnull=False, published_at__gte=models.F('approved_at'))
                ),
                name='work_case_published_after_approval',
            ),
        ]


class CustomerMemo(models.Model):
    identity = models.CharField(max_length=64, unique=True)
    note = models.TextField(max_length=1000)
    revision = models.PositiveIntegerField(default=0)
    updated_at = models.DateTimeField()


class TechnicianSettlement(models.Model):
    technician = models.ForeignKey(Technician, on_delete=models.PROTECT)
    month = models.DateField()
    revision = models.PositiveIntegerField(default=0)
    net = models.BigIntegerField()
    rate = models.PositiveSmallIntegerField()
    adjustment = models.IntegerField()
    reason = models.CharField(max_length=300, blank=True)
    amount = models.BigIntegerField()
    confirmed_at = models.DateTimeField(null=True)
    paid_at = models.DateTimeField(null=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["technician", "month"], name="unique_worker_month"),
        ]
