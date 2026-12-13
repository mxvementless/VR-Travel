from django.contrib import admin

from .models import Booking, Destination, PanoramaScene, Review, Tag, VRTour


class PanoramaSceneInline(admin.TabularInline):
    model = PanoramaScene
    extra = 0


@admin.register(Destination)
class DestinationAdmin(admin.ModelAdmin):
    list_display = ("name", "country", "region")
    list_filter = ("country", "region")
    search_fields = ("name", "country", "region")


@admin.register(Tag)
class TagAdmin(admin.ModelAdmin):
    search_fields = ("name", "slug")
    prepopulated_fields = {"slug": ("name",)}


@admin.register(VRTour)
class TourAdmin(admin.ModelAdmin):
    list_display = ("title", "destination", "guide", "price", "is_published")
    list_filter = ("is_published", "destination__country", "tags")
    list_select_related = ("destination", "guide")
    search_fields = ("title", "description", "destination__name", "guide__username")
    prepopulated_fields = {"slug": ("title",)}
    filter_horizontal = ("tags",)
    inlines = (PanoramaSceneInline,)


@admin.register(Booking)
class BookingAdmin(admin.ModelAdmin):
    list_display = ("tour", "user", "scheduled_at", "status", "notified_at")
    list_filter = ("status", "scheduled_at")
    list_select_related = ("tour", "user")
    search_fields = ("tour__title", "user__username")
    readonly_fields = ("tour", "user", "scheduled_at", "status", "vr_code", "notified_at", "created_at")

    def has_add_permission(self, request):
        return False


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ("tour", "user", "rating", "created_at")
    list_filter = ("rating",)
    list_select_related = ("tour", "user")
    search_fields = ("tour__title", "comment", "user__username")
