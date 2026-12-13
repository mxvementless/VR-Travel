from rest_framework.routers import DefaultRouter

from .api_views import BookingViewSet, DestinationViewSet, VRTourViewSet

router = DefaultRouter()
router.register("destinations", DestinationViewSet)
router.register("tours", VRTourViewSet, basename="tour")
router.register("bookings", BookingViewSet, basename="booking")
urlpatterns = router.urls
