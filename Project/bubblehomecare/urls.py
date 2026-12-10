from urllib.parse import urlencode

from django.conf import settings
from django.shortcuts import render
from django.urls import path
from django.views.decorators.clickjacking import xframe_options_sameorigin
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.generic import TemplateView

from bookings import views
from operations import views as operations_views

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
    path("api/services", views.services, name="services"),
    path("api/bookings", views.book, name="book"),
    path("api/bookings/lookup", views.lookup, name="lookup"),
    path("api/admin/orders", operations_views.orders, name="admin_orders"),
    path("api/admin/orders/dispatch", operations_views.save_dispatch, name="save_order_dispatch"),
]
