from django.db import transaction
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from .models import PanoramaScene, Review, VRTour
from .services import invalidate_catalog


@receiver(post_save, sender=VRTour)
@receiver(post_delete, sender=VRTour)
@receiver(post_save, sender=PanoramaScene)
@receiver(post_delete, sender=PanoramaScene)
@receiver(post_save, sender=Review)
@receiver(post_delete, sender=Review)
def catalog_changed(sender, using, **kwargs):
    if not kwargs.get("raw"):
        transaction.on_commit(invalidate_catalog, using=using, robust=True)
