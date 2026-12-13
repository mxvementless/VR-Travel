import secrets
import string
from smtplib import SMTPException

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db import IntegrityError, OperationalError, transaction
from django.utils import timezone

from .models import Booking

CODE_ALPHABET = string.ascii_uppercase + string.digits


def generate_vr_code():
    first = "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))
    second = "".join(secrets.choice(CODE_ALPHABET) for _ in range(4))
    return f"VR-{first}-{second}"


@shared_task(autoretry_for=(OperationalError, IntegrityError, SMTPException, OSError), retry_backoff=True,
             retry_kwargs={"max_retries": 5})
def confirm_booking(booking_id):
    with transaction.atomic():
        booking = Booking.objects.select_for_update().filter(pk=booking_id).first()
        if booking is None or booking.status == Booking.Status.CANCELLED:
            return
        if booking.status == Booking.Status.PENDING:
            if booking.scheduled_at <= timezone.now():
                booking.status = Booking.Status.CANCELLED
                booking.save(update_fields=["status"])
                return
            booking.vr_code = generate_vr_code()
            booking.status = Booking.Status.CONFIRMED
            booking.save(update_fields=["vr_code", "status"])
    send_confirmation(booking_id)


def send_confirmation(booking_id):
    with transaction.atomic():
        booking = (Booking.objects.select_for_update(of=("self",)).select_related("user", "tour")
                   .filter(pk=booking_id, status=Booking.Status.CONFIRMED).first())
        if booking is None or booking.notified_at is not None or not booking.user.email:
            return
        sent = send_mail(
            "VR-Travel — бронирование подтверждено",
            f"{booking.tour.title}\n"
            f"Сеанс: {timezone.localtime(booking.scheduled_at):%d.%m.%Y %H:%M}\n"
            f"VR-код: {booking.vr_code}",
            settings.DEFAULT_FROM_EMAIL,
            [booking.user.email],
        )
        if sent:
            booking.notified_at = timezone.now()
            booking.save(update_fields=["notified_at"])
