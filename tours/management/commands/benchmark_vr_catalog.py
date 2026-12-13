from time import perf_counter

from django.core.cache import cache
from django.core.management.base import BaseCommand, CommandError
from django.db import connection
from django.db.models import Avg
from django.test import Client
from django.test.utils import CaptureQueriesContext
from django.urls import reverse

from tours.models import VRTour
from tours.services import CATALOG_KEY, tour_cards


def card(tour, rating, scenes):
    return (tour.pk, tour.destination.name, tour.guide.username, tuple(
        tag.slug for tag in tour.tags.all()
    ), rating, scenes)


class Command(BaseCommand):
    help = "Сравнивает SQL для одних и тех же карточек и считает запросы веб-каталога."

    def handle(self, *args, **options):
        queryset = VRTour.objects.filter(is_published=True)
        count = queryset.count()
        if not count:
            raise CommandError("Нужна хотя бы одна опубликованная экскурсия.")
        with CaptureQueriesContext(connection) as naive:
            baseline = [
                card(tour, tour.reviews.aggregate(rating=Avg("rating"))["rating"], tour.scenes.count())
                for tour in queryset
            ]
        with CaptureQueriesContext(connection) as optimized:
            current = [
                card(tour, tour.avg_rating, tour.scenes_count) for tour in tour_cards(queryset.all())
            ]
        if baseline != current:
            raise CommandError("Сравниваемые наборы результатов различаются.")
        client = Client(HTTP_HOST="localhost")
        cache.delete(CATALOG_KEY)
        self.stdout.write(f"database={connection.vendor}; tours={count}")
        self.stdout.write(f"card_queries_baseline={len(naive)}; card_queries_optimized={len(optimized)}")
        for mode in ("miss", "hit"):
            start = perf_counter()
            with CaptureQueriesContext(connection) as queries:
                response = client.get(reverse("tours:catalog"))
            elapsed = (perf_counter() - start) * 1000
            if response.status_code != 200:
                raise CommandError(f"Каталог вернул HTTP {response.status_code}.")
            self.stdout.write(f"catalog_{mode}: sql={len(queries)}; elapsed_ms={elapsed:.2f}")
