from django.urls import path

from . import views

app_name = "tours"
urlpatterns = [
    path("tours/", views.TourListView.as_view(), name="catalog"),
    path("guide/", views.GuideTourListView.as_view(), name="guide"),
    path("tours/create/", views.TourCreateView.as_view(), name="create"),
    path("tours/<slug:slug>/", views.TourDetailView.as_view(), name="detail"),
    path("tours/<slug:slug>/edit/", views.TourUpdateView.as_view(), name="edit"),
    path("tours/<slug:slug>/delete/", views.TourDeleteView.as_view(), name="delete"),
    path("tours/<slug:slug>/book/", views.BookingCreateView.as_view(), name="book"),
    path("tours/<slug:slug>/review/", views.ReviewCreateView.as_view(), name="review"),
    path("bookings/", views.BookingListView.as_view(), name="bookings"),
    path("bookings/<int:pk>/", views.BookingDetailView.as_view(), name="booking-detail"),
    path("bookings/<int:pk>/status/", views.BookingStatusView.as_view(), name="booking-status"),
    path("bookings/<int:pk>/cancel/", views.BookingCancelView.as_view(), name="booking-cancel"),
]
