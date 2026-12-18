from urllib.parse import urlencode

from django.conf import settings
from django.shortcuts import render
from django.urls import path
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView

from bookings import views
from operations import views as operations_views
from operations import chat as chat_views
from operations.worker import worker
from operations import analytics, billing, reports, management_views

home = ensure_csrf_cookie(TemplateView.as_view(template_name="BubbleHomeCare.html"))

@xframe_options_sameorigin
def dispatch_map(request):
    sdk_url = ""
    if settings.TMAP_WEB_APP_KEY:
        query = urlencode({"version": "1", "appKey": settings.TMAP_WEB_APP_KEY})
        sdk_url = f"https://apis.openapi.sk.com/tmap/jsv2?{query}"
    return render(request, "admin/bookings/map.html", {"tmap_sdk_url": sdk_url})


urlpatterns = [
    path("", home, name="home"),
    path("BubbleHomeCare.html", home),
    path("dispatch-map/", dispatch_map, name="dispatch_map"),
    *[path(f"api/worker/{action}", worker, {"action": action})
      for action in ("technicians", "schedule", "status", "photo", "report", "save-report", "job-photo", "billing", "bill")],
    path("api/admin/customers", management_views.customers),
    path("api/admin/settlements", management_views.settlements),
    path("api/admin/dashboard", analytics.dashboard),
    path("api/admin/revenue", analytics.revenue),
    path("api/admin/billing", billing.admin_billing),
    path("api/bookings/result-photo", operations_views.customer_booking_action, {"action": "result-photo"}),
    path("api/admin/reports", reports.admin_reports),
    path("api/admin/reports/<slug:receipt_no>/photos/<int:photo_id>", reports.admin_photo),
    path("api/services", views.services, name="services"),
    path("api/chat", chat_views.chat, name="chat"),
    path("api/admin/chat", chat_views.chat_admin, name="chat_admin"),
    path("api/bookings", views.book, name="book"),
    path("api/bookings/lookup", views.lookup, name="lookup"),
    path("api/bookings/list", operations_views.customer_booking_action, {"action": "list"}),
    path("api/bookings/update", operations_views.customer_booking_action, {"action": "update"}),
    path("api/bookings/cancel", operations_views.customer_booking_action, {"action": "cancel"}),
    path("api/admin/bookings/<slug:receipt_no>/confirm", operations_views.confirm_booking),
    path("api/admin/bookings/<slug:receipt_no>/photos/<int:photo_id>", operations_views.booking_photo),
    path("api/bookings/address-search", operations_views.customer_booking_address_search, name="customer_booking_address_search"),
    path("api/admin/orders", operations_views.orders, name="admin_orders"),
    path("api/admin/bookings", operations_views.booking_directory, name="admin_bookings"),
    path("api/admin/bookings/add", operations_views.add_booking, name="admin_add_booking"),
    path("api/admin/bookings/address-search", operations_views.booking_address_search, name="admin_booking_address_search"),
    path("api/admin/bookings/<slug:receipt_no>", operations_views.manage_booking, name="admin_manage_booking"),
    path("api/admin/technicians", operations_views.technicians, name="admin_technicians"),
    path("api/admin/technicians/add", operations_views.add_technician, name="admin_add_technician"),
    path("api/admin/technicians/<int:technician_id>/delete", operations_views.delete_technician, name="admin_delete_technician"),
    path("api/admin/orders/dispatch", operations_views.save_dispatch, name="save_order_dispatch"),
    path("api/admin/orders/teams", operations_views.configure_dispatch_day, name="configure_dispatch_day"),
]
