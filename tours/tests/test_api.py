from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth.models import Permission, User
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from tours.models import Booking, Destination, PanoramaScene, VRTour

from .test_web import LOCAL_CACHE


@override_settings(CACHES=LOCAL_CACHE)
class VRTravelAPITests(APITestCase):
    @classmethod
    def setUpTestData(cls):
        cls.guide = User.objects.create_user("guide", password="api-demo-password")
        cls.guide.user_permissions.add(Permission.objects.get(codename="add_vrtour"))
        cls.tourist = User.objects.create_user("tourist", password="api-demo-password")
        cls.other = User.objects.create_user("other", password="api-demo-password")
        cls.destination = Destination.objects.create(
            name="Шеркала", country="Казахстан", region="Мангистау", latitude=44, longitude=52,
        )
        data = {"description": "Маршрут", "destination": cls.destination, "guide": cls.guide,
                "duration_minutes": 30, "price": 1200}
        cls.tour = VRTour.objects.create(title="Шеркала", slug="sherkala", is_published=True, **data)
        cls.draft = VRTour.objects.create(title="Черновик", slug="draft", **data)
        PanoramaScene.objects.create(tour=cls.tour, title="Вид", order=1, image="demo/sherkala-1.jpg")
        cls.booking = Booking.objects.create(user=cls.other, tour=cls.tour,
                                            scheduled_at=timezone.now()+timedelta(days=1))

    def authenticate(self, user):
        response = self.client.post(reverse("api-token"), {
            "username": user.username, "password": "api-demo-password",
        }, format="json")
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response.headers["Cache-Control"])
        self.client.credentials(HTTP_AUTHORIZATION="Token " + response.data["token"])

    def test_public_tours_destinations_details_and_scenes(self):
        result = self.client.get(reverse("tour-list")).data
        self.assertEqual(result["count"], 1)
        self.assertNotIn("scenes", result["results"][0])
        self.assertEqual(self.client.get(reverse("destination-list")).data["count"], 1)
        detail = self.client.get(reverse("tour-detail", args=[self.tour.pk]))
        self.assertEqual(detail.data["destination"]["name"], "Шеркала")
        self.assertEqual(len(detail.data["scenes"]), 1)
        scenes = self.client.get(reverse("tour-scenes", args=[self.tour.pk]))
        self.assertEqual(scenes.data[0]["panorama_url"], "http://testserver/media/demo/sherkala-1.jpg")
        self.assertEqual(self.client.get(reverse("tour-list"), {"destination": "bad"}).status_code, 400)
        self.assertEqual(self.client.get(reverse("tour-detail", args=[self.draft.pk])).status_code, 404)
        self.assertEqual(self.client.get(reverse("tour-scenes", args=[self.draft.pk])).status_code, 404)
        html = self.client.get(reverse("tour-list"), HTTP_ACCEPT="text/html")
        self.assertContains(html, "Django REST framework")

    @patch("tours.services.queue_confirmation")
    def test_token_booking_auth_idor_and_input_ownership(self, queue):
        url = reverse("booking-list")
        payload = {"tour": self.tour.pk, "scheduled_at": (timezone.now()+timedelta(days=2)).isoformat(),
                   "user": self.other.pk, "status": "CONFIRMED", "vr_code": "VR-FAKE-FAKE"}
        self.assertEqual(self.client.get(url).status_code, 401)
        self.authenticate(self.tourist)
        with self.captureOnCommitCallbacks(execute=True):
            created = self.client.post(url, payload, format="json")
            self.assertEqual(created.status_code, 201)
            self.assertEqual(created.data["user"], self.tourist.pk)
            self.assertEqual(created.data["status"], "PENDING")
            self.assertIsNone(created.data["vr_code"])
        booked = created.data["id"]
        queue.assert_called_once_with(booked)
        self.assertEqual(self.client.get(url).data["count"], 1)
        self.assertEqual(self.client.get(reverse("booking-detail", args=[self.booking.pk])).status_code, 404)
        self.assertEqual(self.client.post(reverse("booking-cancel", args=[self.booking.pk])).status_code, 404)
        detail = self.client.get(reverse("booking-detail", args=[booked]))
        self.assertEqual(detail.status_code, 200)
        self.assertIn("no-store", detail.headers["Cache-Control"])
        self.assertEqual(self.client.patch(reverse("booking-detail", args=[booked]), payload).status_code, 405)
        cancel = self.client.post(reverse("booking-cancel", args=[booked]))
        self.assertEqual(cancel.data["status"], "CANCELLED")
        self.assertEqual(self.client.post(url, payload | {"tour": self.draft.pk}).status_code, 400)
        self.assertEqual(self.client.post(url, payload | {"scheduled_at": "2000-01-01T11:00:00Z"}).status_code, 400)

    def test_guide_write_permissions_and_owner_immutability(self):
        payload = {"title": "New", "slug": "new", "description": "Test",
                   "guide": self.other.pk, "destination": self.destination.pk,
                   "duration_minutes": 10, "price": "0.00"}
        self.authenticate(self.tourist)
        self.assertEqual(self.client.post(reverse("tour-list"), payload).status_code, 403)
        self.assertEqual(self.client.patch(reverse("tour-detail", args=[self.tour.pk]),
                                          {"title": "changed"}).status_code, 403)
        self.authenticate(self.guide)
        created = self.client.post(reverse("tour-list"), payload)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(created.data["guide"], self.guide.pk)
        detail = reverse("tour-detail", args=[created.data["id"]])
        self.assertEqual(self.client.patch(detail, {"is_published": True, "guide": self.other.pk}).status_code, 200)
        self.assertEqual(VRTour.objects.get(pk=created.data["id"]).guide, self.guide)
        self.assertEqual(self.client.delete(detail).status_code, 204)
        self.assertEqual(self.client.delete(reverse("tour-detail", args=[self.tour.pk])).status_code, 409)

    def test_session_authentication(self):
        self.client.force_login(self.other)
        self.assertEqual(self.client.get(reverse("booking-list")).data["count"], 1)
