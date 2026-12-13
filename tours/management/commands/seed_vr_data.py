from decimal import Decimal

from django.conf import settings
from django.contrib.auth.models import Group, Permission, User
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from tours.models import Destination, PanoramaScene, Review, Tag, VRTour

DEMO_PASSWORD = "VR-Study-2026!"
DATA = [
    ("sherkala", "Шеркала", "44.260", "52.005", "Горы", "mountains", 25, 1900,
     "Поднимитесь к обзорной площадке у горы Шеркала и рассмотрите её склоны с двух ракурсов."),
    ("bozzhyra", "Бозжыра", "43.414", "54.071", "Каньоны", "canyons", 35, 2500,
     "Осмотрите меловые останцы и панораму урочища Бозжыра на плато Устюрт."),
    ("tuzbair", "Тузбаир", "44.026", "53.249", "Солончаки", "salt-flats", 30, 2100,
     "Проследите линию обрыва над солончаком Тузбаир и загляните на вторую точку обзора."),
]


class Command(BaseCommand):
    help = "Добавляет демонстрационный каталог и учебные аккаунты в локальном режиме."

    def add_arguments(self, parser):
        parser.add_argument("--if-empty", action="store_true",
                            help="Пропустить автоматическое заполнение уже используемой базы.")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEMO_MODE:
            raise CommandError("Учебные данные разрешены только при DEMO_MODE=True.")

        if options["if_empty"] and (VRTour.objects.exists() or User.objects.exists()):
            self.stdout.write("База уже используется. Автоматическое заполнение пропущено.")
            return

        group, _ = Group.objects.get_or_create(name="VR-гиды")
        group.permissions.add(Permission.objects.get(
            content_type__app_label="tours", codename="add_vrtour",
        ))
        users = {}
        for username in ("tourist1", "tourist2", "vrguide", "vradmin"):
            user, created = User.objects.get_or_create(
                username=username, defaults={"email": f"{username}@example.test"},
            )
            if created:
                user.is_staff = user.is_superuser = username == "vradmin"
                user.set_password(DEMO_PASSWORD)
                user.save()
                if username == "vrguide":
                    user.groups.add(group)
            users[username] = user
        guide = users["vrguide"]
        if not guide.groups.filter(pk=group.pk).exists():
            raise CommandError("Имя vrguide уже используется за пределами учебной группы.")

        for slug, title, lat, lon, category, tag_slug, duration, price, description in DATA:
            destination, _ = Destination.objects.get_or_create(
                name=title, country="Казахстан", region="Мангистауская область",
                defaults={
                    "latitude": Decimal(lat), "longitude": Decimal(lon), "description": description,
                    "cover": f"demo/{slug}-cover.jpg",
                },
            )
            tag, _ = Tag.objects.get_or_create(slug=tag_slug, defaults={"name": category})
            tour, created = VRTour.objects.get_or_create(slug=slug, defaults={
                "title": title, "guide": guide, "destination": destination,
                "description": description, "duration_minutes": duration, "price": price,
                "is_published": True,
            })
            if not created and (tour.guide_id != guide.pk or tour.destination_id != destination.pk):
                raise CommandError(f"Адрес {slug} занят другой экскурсией.")
            if created:
                tour.tags.add(tag)
            for order, name, yaw in [(1, "Первая точка обзора", 26), (2, "Вторая точка обзора", -28)]:
                PanoramaScene.objects.get_or_create(tour=tour, order=order, defaults={
                    "title": name,
                    "description": "Учебная сферическая иллюстрация.",
                    "image": f"demo/{slug}-{order}.jpg",
                    "hotspots": [{"pitch": -4, "yaw": yaw, "text": "Сменить точку обзора",
                                  "target_order": 3 - order}],
                    "is_demo": True,
                })
            Review.objects.get_or_create(user=users["tourist2"], tour=tour, defaults={
                "rating": 5, "comment": "Учебный отзыв. Удобно переключать точки обзора.",
            })
        self.stdout.write(self.style.SUCCESS("Демонстрационный каталог готов."))
