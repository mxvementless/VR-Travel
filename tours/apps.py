from django.apps import AppConfig


class ToursConfig(AppConfig):
    name = "tours"
    verbose_name = "VR-Travel"

    def ready(self):
        from . import signals  # noqa: F401
