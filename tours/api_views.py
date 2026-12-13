from django.db.models.deletion import ProtectedError
from rest_framework import mixins, status, viewsets
from rest_framework.authtoken.views import ObtainAuthToken
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle

from .models import Booking, Destination, VRTour
from .permissions import IsGuideOrAdminOrReadOnly, tour_visibility
from .serializers import (
    BookingSerializer,
    DestinationSerializer,
    PanoramaSceneSerializer,
    VRTourDetailSerializer,
    VRTourListSerializer,
    VRTourWriteSerializer,
)
from .services import cancel_booking, filter_tours, tour_cards, tour_detail


class TokenView(ObtainAuthToken):
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "token"
    permission_classes = [AllowAny]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        return response


class DestinationViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Destination.objects.all()
    serializer_class = DestinationSerializer
    permission_classes = [AllowAny]


class VRTourViewSet(viewsets.ModelViewSet):
    permission_classes = [IsGuideOrAdminOrReadOnly]

    def get_queryset(self):
        if self.action == "list":
            params = self.request.query_params
            destination = params.get("destination", "")
            if destination and (not destination.isascii() or not destination.isdecimal()
                                or len(destination) > 18):
                raise ValidationError({"destination": "Укажите числовой ID локации."})
            return filter_tours(
                tour_cards(VRTour.objects.filter(is_published=True)),
                params.get("q", "").strip()[:150], params.get("tag", "")[:50],
                int(destination) if destination else None,
            )
        queryset = VRTour.objects.filter(tour_visibility(self.request.user))
        if self.action == "retrieve":
            return tour_detail(queryset)
        return queryset

    def get_serializer_class(self):
        if self.action == "list":
            return VRTourListSerializer
        if self.action == "retrieve":
            return VRTourDetailSerializer
        if self.action == "scenes":
            return PanoramaSceneSerializer
        return VRTourWriteSerializer

    def perform_create(self, serializer):
        serializer.save(guide=self.request.user)

    def destroy(self, request, *args, **kwargs):
        try:
            return super().destroy(request, *args, **kwargs)
        except ProtectedError:
            return Response({"detail": "У экскурсии есть бронирования. Снимите её с публикации."},
                            status=status.HTTP_409_CONFLICT)

    @action(detail=True)
    def scenes(self, request, pk=None):
        tour = self.get_object()
        return Response(self.get_serializer(tour.scenes.all(), many=True).data)


class BookingViewSet(mixins.CreateModelMixin, mixins.ListModelMixin, mixins.RetrieveModelMixin,
                     viewsets.GenericViewSet):
    serializer_class = BookingSerializer
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if not self.request.user.is_authenticated:
            return Booking.objects.none()
        return Booking.objects.filter(user=self.request.user).select_related("tour")

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response["Cache-Control"] = "private, no-store"
        return response

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        booking = self.get_object()
        cancel_booking(booking=booking)
        booking.refresh_from_db()
        return Response(self.get_serializer(booking).data)
