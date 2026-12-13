from pathlib import Path
from uuid import uuid4

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import (
    MaxValueValidator,
    MinValueValidator,
    URLValidator,
)
from django.db import models
from django.db.models import Q
from django.urls import reverse
from django.utils import timezone

validate_panorama_url = URLValidator(schemes=["https", "http"])
IMAGE_EXTENSIONS = {"JPEG": ".jpg", "PNG": ".png", "WEBP": ".webp"}


def image_upload_path(instance, filename):
    folder = "covers" if isinstance(instance, Destination) else "panoramas"
    return f"uploads/{folder}/{uuid4().hex}{Path(filename).suffix.lower()}"


def validate_image(value):
    from PIL import Image

    if not value or getattr(value, "_committed", False):
        return
    if value.size > 12 * 1024 * 1024:
        raise ValidationError("Размер изображения не должен превышать 12 МБ.")
    file = value.file
    try:
        file.seek(0)
        with Image.open(file) as image:
            if image.format not in IMAGE_EXTENSIONS or image.width * image.height > 24_000_000:
                raise ValidationError("Допустимы JPEG, PNG и WebP до 24 мегапикселей.")
            if Path(value.name).suffix.lower() not in {
                IMAGE_EXTENSIONS[image.format], ".jpeg" if image.format == "JPEG" else "",
            }:
                raise ValidationError("Расширение файла должно соответствовать формату изображения.")
            image.verify()
    except (OSError, SyntaxError, Image.DecompressionBombError) as error:
        raise ValidationError("Некорректное изображение.") from error
    finally:
        file.seek(0)


def validate_future(value):
    if value <= timezone.now():
        raise ValidationError("Выберите дату и время в будущем.")


def validate_hotspots(value):
    if not isinstance(value, list) or len(value) > 40:
        raise ValidationError("Точки перехода должны быть списком до 40 элементов.")
    for spot in value:
        if not isinstance(spot, dict) or set(spot) != {"pitch", "yaw", "text", "target_order"}:
            raise ValidationError("Для точки нужны pitch, yaw, text и target_order.")
        if (
            type(spot["pitch"]) not in (int, float) or not -90 <= spot["pitch"] <= 90
            or type(spot["yaw"]) not in (int, float) or not -180 <= spot["yaw"] <= 180
            or not isinstance(spot["text"], str) or len(spot["text"]) > 120
            or type(spot["target_order"]) is not int or spot["target_order"] < 1
        ):
            raise ValidationError("Некорректные координаты, подпись или номер сцены.")


class Destination(models.Model):
    name = models.CharField("Название", max_length=120)
    country = models.CharField("Страна", max_length=80)
    region = models.CharField("Город или регион", max_length=100)
    description = models.TextField("Описание")
    latitude = models.DecimalField(max_digits=9, decimal_places=6, validators=[
        MinValueValidator(-90), MaxValueValidator(90),
    ])
    longitude = models.DecimalField(max_digits=9, decimal_places=6, validators=[
        MinValueValidator(-180), MaxValueValidator(180),
    ])
    cover = models.ImageField(upload_to=image_upload_path, blank=True, validators=[validate_image])

    class Meta:
        ordering = ("name", "pk")
        constraints = [models.UniqueConstraint(
            fields=["name", "country", "region"], name="unique_destination_place",
        )]

    def __str__(self):
        return self.name


class Tag(models.Model):
    name = models.CharField("Название", max_length=60)
    slug = models.SlugField(unique=True)

    class Meta:
        ordering = ("name", "pk")

    def __str__(self):
        return self.name


class VRTour(models.Model):
    title = models.CharField("Название", max_length=140)
    slug = models.SlugField("Адрес тура (латиница)", max_length=150, unique=True)
    description = models.TextField("Описание")
    destination = models.ForeignKey(Destination, on_delete=models.PROTECT, related_name="tours",
                                    verbose_name="Локация")
    guide = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT,
                              related_name="guided_tours", verbose_name="Гид")
    tags = models.ManyToManyField(Tag, related_name="tours", blank=True, verbose_name="Категории")
    duration_minutes = models.PositiveSmallIntegerField("Длительность, мин", validators=[
        MinValueValidator(1), MaxValueValidator(600),
    ])
    price = models.DecimalField("Стоимость, ₸", max_digits=9, decimal_places=2,
                                validators=[MinValueValidator(0)])
    is_published = models.BooleanField("Опубликовано", default=False, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [models.Index(fields=["is_published", "-created_at"], name="tour_public_created_idx")]
        constraints = [
            models.CheckConstraint(condition=Q(price__gte=0), name="tour_nonnegative_price"),
            models.CheckConstraint(
                condition=Q(duration_minutes__range=(1, 600)), name="tour_duration_range",
            ),
        ]

    def __str__(self):
        return self.title

    def get_absolute_url(self):
        return reverse("tours:detail", args=[self.slug])


class PanoramaScene(models.Model):
    tour = models.ForeignKey(VRTour, on_delete=models.CASCADE, related_name="scenes")
    title = models.CharField("Название", max_length=140)
    description = models.TextField("Описание", blank=True)
    order = models.PositiveSmallIntegerField("Порядок", validators=[MinValueValidator(1)])
    panorama_url = models.URLField("URL панорамы", blank=True, validators=[validate_panorama_url])
    image = models.ImageField("Файл панорамы", upload_to=image_upload_path, blank=True,
                              validators=[validate_image])
    hotspots = models.JSONField(default=list, blank=True, validators=[validate_hotspots])
    is_demo = models.BooleanField("Демонстрационное изображение", default=False)

    class Meta:
        ordering = ("order", "pk")
        constraints = [
            models.UniqueConstraint(fields=["tour", "order"], name="unique_tour_scene_order"),
            models.CheckConstraint(condition=Q(order__gte=1), name="scene_positive_order"),
            models.CheckConstraint(
                condition=(Q(image="") & ~Q(panorama_url="")) | (~Q(image="") & Q(panorama_url="")),
                name="scene_one_image_source",
            ),
        ]

    def clean(self):
        if bool(self.image) == bool(self.panorama_url):
            raise ValidationError("Укажите один источник панорамы — файл или URL.")

    def __str__(self):
        return self.title

    @property
    def panorama(self):
        return self.image.url if self.image else self.panorama_url


class Booking(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Ожидает подтверждения"
        CONFIRMED = "CONFIRMED", "Подтверждено"
        CANCELLED = "CANCELLED", "Отменено"

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="bookings")
    tour = models.ForeignKey(VRTour, on_delete=models.PROTECT, related_name="bookings")
    scheduled_at = models.DateTimeField("Дата и время сеанса", validators=[validate_future])
    status = models.CharField(max_length=9, choices=Status.choices, default=Status.PENDING)
    vr_code = models.CharField(max_length=12, null=True, blank=True, unique=True, editable=False)
    notified_at = models.DateTimeField(null=True, blank=True, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        indexes = [models.Index(fields=["user", "-created_at"], name="booking_user_created_idx")]
        constraints = [models.CheckConstraint(
            condition=(Q(status="PENDING", vr_code__isnull=True)
                       | (Q(status="CONFIRMED", vr_code__isnull=False) & ~Q(vr_code=""))
                       | Q(status="CANCELLED")),
            name="booking_valid_state",
        )]

    def __str__(self):
        return f"{self.tour} — {self.get_status_display()}"

    def get_absolute_url(self):
        return reverse("tours:booking-detail", args=[self.pk])


class Review(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="reviews")
    tour = models.ForeignKey(VRTour, on_delete=models.CASCADE, related_name="reviews")
    rating = models.PositiveSmallIntegerField("Оценка", validators=[MinValueValidator(1), MaxValueValidator(5)])
    comment = models.TextField("Комментарий", max_length=2000)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ("-created_at", "-pk")
        constraints = [
            models.UniqueConstraint(fields=["user", "tour"], name="unique_user_tour_review"),
            models.CheckConstraint(condition=Q(rating__range=(1, 5)), name="review_rating_range"),
        ]

    def __str__(self):
        return f"{self.tour} — {self.rating}/5"
