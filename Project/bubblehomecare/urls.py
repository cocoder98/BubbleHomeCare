from django.urls import path
from django.views.generic import TemplateView

from bookings import views

home = TemplateView.as_view(template_name="BubbleHomeCare.html")

urlpatterns = [
    path("", home, name="home"),
    path("BubbleHomeCare.html", home),
    path("api/services", views.services, name="services"),
    path("api/bookings", views.book, name="book"),
    path("api/bookings/lookup", views.lookup, name="lookup"),
]
