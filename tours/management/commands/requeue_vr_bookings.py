from django.core.management.base import BaseCommand, CommandError
from django.db.models import Q

from tours.models import Booking
from tours.services import queue_confirmation


class Command(BaseCommand):
    help = "Повторно ставит в очередь ожидающие бронирования и недоставленные уведомления."

    def handle(self, *args, **options):
        pending = Booking.objects.filter(
            Q(status=Booking.Status.PENDING)
            | (Q(status=Booking.Status.CONFIRMED, notified_at__isnull=True) & ~Q(user__email="")),
        )
        count = 0
        for pk in pending.values_list("pk", flat=True).iterator():
            if not queue_confirmation(pk):
                raise CommandError(f"Брокер недоступен. Поставлено в очередь: {count}.")
            count += 1
        self.stdout.write(self.style.SUCCESS(f"Поставлено в очередь: {count}."))
