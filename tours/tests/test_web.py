import re
from datetime import timedelta
from io import BytesIO, StringIO
from smtplib import SMTPException
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.core import mail
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.core.management.base import CommandError
from django.db import IntegrityError, transaction
from django.test import Client, TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from PIL import Image

from tours.forms import BookingForm, TourForm
from tours.models import Booking, Destination, PanoramaScene, Review, Tag, VRTour
from tours.services import CATALOG_KEY, catalog_ids
from tours.tasks import confirm_booking

LOCAL_CACHE = {"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}}


@override_settings(CACHES=LOCAL_CACHE, EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
class VRTravelWebTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.guide = User.objects.create_user("guide", password="demo-test-password")
        cls.guide.user_permissions.add(Permission.objects.get(codename="add_vrtour"))
        cls.tourist = User.objects.create_user("visitor", email="visitor@example.test",
                                               password="demo-test-password")
        cls.other = User.objects.create_user("other")
        cls.admin = User.objects.create_superuser("administrator")
        cls.destination = Destination.objects.create(
            name="Бозжыра", country="Казахстан", region="Мангистау", latitude=43, longitude=54,
        )
        cls.tag = Tag.objects.create(name="Каньоны", slug="canyons")
        cls.tour = VRTour.objects.create(title="Панорама Бозжыры", slug="test-bozzhyra",
                                       description="Описание", destination=cls.destination,
                                       guide=cls.guide, price=1500, duration_minutes=30, is_published=True)
        cls.tour.tags.add(cls.tag)
        cls.first = PanoramaScene.objects.create(
            tour=cls.tour, title="Обзор", order=1, image="demo/bozzhyra-1.jpg", is_demo=True,
            hotspots=[{"pitch": 0, "yaw": 30, "text": "</script><b>", "target_order": 2}],
        )
        cls.second = PanoramaScene.objects.create(
            tour=cls.tour, title="Плато", order=2, image="demo/bozzhyra-2.jpg", is_demo=True,
        )
        cls.booking = Booking.objects.create(
            user=cls.tourist, tour=cls.tour, scheduled_at=timezone.now()+timedelta(days=1),
        )

    def setUp(self):
        cache.clear()

    def date_input(self):
        return timezone.localtime(timezone.now() + timedelta(days=2)).strftime("%Y-%m-%dT%H:%M")

    def tour_data(self, **kwargs):
        data = {"title": "Тузбаир", "slug": "tuzbair", "description": "Маршрут",
                "destination": self.destination.pk, "tags": [self.tag.pk], "price": "1000",
                "duration_minutes": 40, "is_published": True}
        return data | kwargs

    def test_model_relationships_and_constraints(self):
        self.assertEqual(str(self.destination), "Бозжыра")
        self.assertEqual(str(self.tour), self.tour.title)
        self.assertEqual(str(self.first), "Обзор")
        self.assertEqual(self.tour.get_absolute_url(), "/tours/test-bozzhyra/")
        self.assertEqual(self.tag.tours.get(), self.tour)
        self.assertEqual(list(self.tour.scenes.all()), [self.first, self.second])
        with self.assertRaises(IntegrityError), transaction.atomic():
            Review.objects.create(tour=self.tour, user=self.tourist, rating=6, comment="bad")
        with self.assertRaises(IntegrityError), transaction.atomic():
            PanoramaScene.objects.create(tour=self.tour, title="Дубликат", order=1,
                                         image="demo/bozzhyra-1.jpg")

    def test_upload_checks_content_size_and_uuid(self):
        image = BytesIO()
        Image.new("RGB", (10, 5)).save(image, "JPEG")
        self.destination.cover = SimpleUploadedFile("photo.jpg", image.getvalue())
        self.destination.full_clean(exclude=("description",))
        name = self.destination.cover.field.generate_filename(self.destination, "photo.jpg")
        self.assertRegex(name.replace(chr(92), "/"), r"^uploads/covers/[0-9a-f]{32}\.jpg$")
        for filename, data in [
            ("page.jpg", b"<html>text</html>"), ("photo.png", image.getvalue()),
            ("photo.jpg", b"0" * (12 * 1024 * 1024 + 1)),
        ]:
            with self.subTest(filename=filename):
                self.destination.cover = SimpleUploadedFile(filename, data)
                with self.assertRaises(ValidationError):
                    self.destination.full_clean(exclude=("description",))

    def test_tour_detail_has_safe_interactive_viewer(self):
        response = self.client.get(self.tour.get_absolute_url())
        self.assertContains(response, 'id="panorama-viewer"')
        self.assertContains(response, "pannellum.js")
        self.assertContains(response, 'id="vr-scenes-data"')
        self.assertContains(response, r"\u003C/script\u003E\u003Cb\u003E")
        self.assertNotContains(response, "</script><b>")
        data = response.context["scenes_data"]
        self.assertEqual(data[str(self.first.pk)]["hotSpots"][0]["sceneId"], str(self.second.pk))

    def test_past_booking_and_bad_tour_values(self):
        self.assertFalse(BookingForm({"scheduled_at": "2000-01-01T12:00"}).is_valid())
        self.assertFalse(TourForm(self.tour_data(duration_minutes=0, price="-1")).is_valid())
        self.client.force_login(self.tourist)
        response = self.client.post(reverse("tours:book", args=[self.tour.slug]),
                                    {"scheduled_at": "2000-01-01T12:00"})
        self.assertFormError(response.context["form"], "scheduled_at", "Выберите дату и время в будущем.")
        self.assertEqual(Booking.objects.count(), 1)

    def test_filters_and_public_catalog(self):
        response = self.client.get(reverse("tours:catalog"), {"q": "Бозжыра", "tag": "canyons",
                                                             "destination": self.destination.pk})
        self.assertEqual(list(response.context["tours"]), [self.tour])
        missing = self.client.get(reverse("tours:catalog"), {"q": "Несуществующий"})
        self.assertEqual(list(missing.context["tours"]), [])

    def test_cache_miss_hit_invalidation_and_refill(self):
        with self.assertNumQueries(1):
            self.assertEqual(catalog_ids(), [self.tour.pk])
        self.assertIsNotNone(cache.get(CATALOG_KEY))
        with self.assertNumQueries(0):
            self.assertEqual(catalog_ids(), [self.tour.pk])
        self.tour.is_published = False
        with self.captureOnCommitCallbacks(execute=True):
            self.tour.save(update_fields=["is_published"])
            self.assertIsNotNone(cache.get(CATALOG_KEY))
        self.assertIsNone(cache.get(CATALOG_KEY))
        self.assertEqual(catalog_ids(), [])
        self.assertIsNotNone(cache.get(CATALOG_KEY))
        with self.captureOnCommitCallbacks(execute=True):
            self.second.delete()
        self.assertIsNone(cache.get(CATALOG_KEY))

    def test_booking_ownership_and_http_methods(self):
        detail = self.booking.get_absolute_url()
        cancel = reverse("tours:booking-cancel", args=[self.booking.pk])
        status = reverse("tours:booking-status", args=[self.booking.pk])
        self.assertEqual(self.client.get(detail).status_code, 302)
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(detail).status_code, 404)
        self.assertEqual(self.client.get(status).status_code, 404)
        self.assertEqual(self.client.post(cancel).status_code, 404)
        self.client.force_login(self.tourist)
        self.assertContains(self.client.get(detail), "Ожидает подтверждения")
        self.assertEqual(self.client.get(cancel).status_code, 405)
        self.assertEqual(self.client.get(status).json(), {"status": "PENDING"})
        self.assertContains(self.client.get(reverse("tours:bookings")), self.tour.title)
        self.assertRedirects(self.client.post(cancel), detail)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.CANCELLED)

    @patch("tours.services.queue_confirmation")
    def test_booking_creation_queues_after_commit_with_server_owner(self, queue):
        self.client.force_login(self.tourist)
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(reverse("tours:book", args=[self.tour.slug]), {
                "scheduled_at": self.date_input(), "user": self.other.pk,
                "status": "CONFIRMED", "vr_code": "VR-FAKE-FAKE",
            })
            queue.assert_not_called()
        created = Booking.objects.exclude(pk=self.booking.pk).get()
        queue.assert_called_once_with(created.pk)
        self.assertRedirects(response, created.get_absolute_url())
        self.assertEqual(created.user, self.tourist)
        self.assertEqual(created.status, Booking.Status.PENDING)
        self.assertIsNone(created.vr_code)

    def test_guide_create_update_delete_and_draft_visibility(self):
        create = reverse("tours:create")
        self.assertEqual(self.client.get(create).status_code, 302)
        self.client.force_login(self.tourist)
        self.assertEqual(self.client.post(create, self.tour_data()).status_code, 403)
        self.client.force_login(self.guide)
        self.assertEqual(self.client.get(create).status_code, 200)
        response = self.client.post(create, self.tour_data(guide=self.other.pk, is_published=False))
        draft = VRTour.objects.get(slug="tuzbair")
        self.assertEqual(draft.guide, self.guide)
        self.assertRedirects(response, draft.get_absolute_url())
        edit = reverse("tours:edit", args=[draft.slug])
        delete = reverse("tours:delete", args=[draft.slug])
        self.client.force_login(self.tourist)
        self.assertEqual(self.client.get(draft.get_absolute_url()).status_code, 404)
        self.assertEqual(self.client.post(edit, self.tour_data()).status_code, 404)
        self.assertEqual(self.client.post(delete).status_code, 404)
        self.client.force_login(self.admin)
        self.assertContains(self.client.get(reverse("tours:guide")), draft.title)
        self.assertEqual(self.client.post(edit, self.tour_data()).status_code, 302)
        self.assertEqual(self.client.get(delete).status_code, 200)
        self.assertEqual(self.client.post(delete).status_code, 302)
        self.assertFalse(VRTour.objects.filter(pk=draft.pk).exists())
        protected = reverse("tours:delete", args=[self.tour.slug])
        self.assertRedirects(self.client.post(protected), self.tour.get_absolute_url())

    def test_review_validated_and_unique(self):
        url = reverse("tours:review", args=[self.tour.slug])
        self.assertEqual(self.client.get(url).status_code, 302)
        self.client.force_login(self.tourist)
        self.assertEqual(self.client.post(url, {"rating": 0, "comment": "Нет"}).status_code, 200)
        self.assertRedirects(self.client.post(url, {"rating": 5, "comment": "Отлично"}),
                             self.tour.get_absolute_url())
        self.assertContains(self.client.post(url, {"rating": 1, "comment": "Снова"}),
                            "Вы уже оставили отзыв")
        self.assertEqual(Review.objects.get(tour=self.tour, user=self.tourist).rating, 5)

    def test_registration_login_logout_and_csrf(self):
        password = "Salt-Canyon-Starlight-679!"
        response = self.client.post(reverse("register"), {
            "username": "student", "email": "student@example.test",
            "password1": password, "password2": password,
        })
        self.assertRedirects(response, reverse("login"))
        user = User.objects.get(username="student")
        self.assertTrue(user.check_password(password))
        self.assertFalse(user.is_staff)
        self.assertRedirects(self.client.post(reverse("login"), {"username": "student", "password": password}),
                             reverse("tours:catalog"))
        self.assertEqual(self.client.get(reverse("logout")).status_code, 405)
        self.assertRedirects(self.client.post(reverse("logout")), reverse("tours:catalog"))
        csrf_client = Client(enforce_csrf_checks=True)
        csrf_client.force_login(self.tourist)
        self.assertEqual(csrf_client.post(reverse("tours:book", args=[self.tour.slug]),
                                         {"scheduled_at": self.date_input()}).status_code, 403)

    def test_task_confirmation_and_idempotency(self):
        confirm_booking.run(self.booking.pk)
        self.booking.refresh_from_db()
        first_code = self.booking.vr_code
        self.assertEqual(self.booking.status, Booking.Status.CONFIRMED)
        self.assertTrue(re.fullmatch(r"VR-[A-Z0-9]{4}-[A-Z0-9]{4}", first_code))
        self.assertIsNotNone(self.booking.notified_at)
        self.assertIn(first_code, mail.outbox[0].body)
        confirm_booking.run(self.booking.pk)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.vr_code, first_code)
        self.assertEqual(len(mail.outbox), 1)

    def test_cancelled_and_expired_bookings_are_not_confirmed(self):
        Booking.objects.filter(pk=self.booking.pk).update(status=Booking.Status.CANCELLED)
        confirm_booking.run(self.booking.pk)
        self.booking.refresh_from_db()
        self.assertIsNone(self.booking.vr_code)
        Booking.objects.filter(pk=self.booking.pk).update(
            status=Booking.Status.PENDING, scheduled_at=timezone.now()-timedelta(days=1),
        )
        confirm_booking.run(self.booking.pk)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.CANCELLED)

    @patch("tours.tasks.send_mail", side_effect=SMTPException("temporary SMTP error"))
    def test_mail_failure_preserves_confirmation_then_retries(self, send):
        with self.assertRaises(SMTPException):
            confirm_booking.run(self.booking.pk)
        self.booking.refresh_from_db()
        self.assertEqual(self.booking.status, Booking.Status.CONFIRMED)
        self.assertIsNone(self.booking.notified_at)
        code = self.booking.vr_code
        send.side_effect = None
        send.return_value = 1
        confirm_booking.run(self.booking.pk)
        self.booking.refresh_from_db()
        self.assertIsNotNone(self.booking.notified_at)
        self.assertEqual(self.booking.vr_code, code)

    @override_settings(DEMO_MODE=True)
    def test_seed_is_idempotent_and_keeps_existing_changes(self):
        call_command("seed_vr_data", stdout=StringIO())
        tour = VRTour.objects.get(slug="sherkala")
        tour.description = "Проверка сохранения редакторского изменения"
        tour.save(update_fields=["description"])
        call_command("seed_vr_data", stdout=StringIO())
        alternate = StringIO()
        call_command("seed_vr_data", "--if-empty", stdout=alternate)
        self.assertIn("заполнение пропущено", alternate.getvalue())
        tour.refresh_from_db()
        self.assertEqual(tour.description, "Проверка сохранения редакторского изменения")
        self.assertEqual(VRTour.objects.filter(slug__in=["sherkala", "tuzbair", "bozzhyra"]).count(), 3)
        self.assertEqual(PanoramaScene.objects.filter(tour__slug="sherkala").count(), 2)
        self.assertTrue(User.objects.get(username="vrguide").has_perm("tours.add_vrtour"))
        self.assertTrue(User.objects.get(username="vradmin").is_superuser)

    @override_settings(DEMO_MODE=False)
    def test_seed_is_disabled_outside_demo(self):
        with self.assertRaises(CommandError):
            call_command("seed_vr_data", stdout=StringIO())

    def test_hub_links_to_real_catalog_and_health(self):
        hub = self.client.get(reverse("hub"))
        html = b"".join(hub.streaming_content).decode()
        self.assertIn('window.location.assign("/tours/")', html)
        self.assertIn('frameStartup.srcdoc = STARTUP_HTML', html)
        self.assertIn("figmaFrame", html)
        self.assertNotIn("DJANGO_HTML", html)
        self.assertEqual(hub.headers["X-Frame-Options"], "DENY")
        self.assertEqual(self.client.get(reverse("health")).json(), {"ready": True})
