import logging
from uuid import uuid4

from django.core.cache import cache
from django.db import transaction
from django.db.models import Avg, Count, Q
from kombu.exceptions import OperationalError

from .models import Booking, VRTour

logger = logging.getLogger(__name__)
CATALOG_KEY = "vr_travel:tour_catalog_ids"
CATALOG_GENERATION_KEY = "vr_travel:tour_catalog_generation"
CATALOG_TTL = 300


def invalidate_catalog():
    cache.set(CATALOG_GENERATION_KEY, uuid4().hex, timeout=None)
    cache.delete(CATALOG_KEY)


def catalog_ids():
    cached = cache.get_many([CATALOG_KEY, CATALOG_GENERATION_KEY])
    generation = cached.get(CATALOG_GENERATION_KEY)
    entry = cached.get(CATALOG_KEY)
    if entry is not None and entry[0] == generation:
        return entry[1]
    ids = list(VRTour.objects.filter(is_published=True).values_list("pk", flat=True))
    cache.set(CATALOG_KEY, (generation, ids), CATALOG_TTL)
    return ids


def tour_cards(queryset=None):
    if queryset is None:
        queryset = VRTour.objects.all()
    return queryset.select_related("destination", "guide").prefetch_related("tags").annotate(
        avg_rating=Avg("reviews__rating"),
        scenes_count=Count("scenes", distinct=True),
    ).order_by("-created_at", "-pk")


def tour_detail(queryset=None):
    return tour_cards(queryset).prefetch_related("scenes", "reviews__user")


def filter_tours(queryset, query="", tag="", destination=None):
    if query:
        queryset = queryset.filter(
            Q(title__icontains=query) | Q(description__icontains=query)
            | Q(destination__name__icontains=query),
        )
    if tag:
        queryset = queryset.filter(tags__slug=tag)
    if destination:
        queryset = queryset.filter(destination_id=destination)
    return queryset


def queue_confirmation(booking_id):
    from .tasks import confirm_booking

    try:
        confirm_booking.apply_async(args=[booking_id], retry=False)
    except (OperationalError, OSError, RuntimeError):
        logger.exception("Could not queue confirmation for booking %s", booking_id)
        return False
    return True


def create_booking(*, user, tour, scheduled_at):
    booking = Booking.objects.create(user=user, tour=tour, scheduled_at=scheduled_at)
    transaction.on_commit(lambda: queue_confirmation(booking.pk))
    return booking


def cancel_booking(*, booking):
    return Booking.objects.filter(pk=booking.pk, status__in=[
        Booking.Status.PENDING, Booking.Status.CONFIRMED,
    ]).update(status=Booking.Status.CANCELLED)
