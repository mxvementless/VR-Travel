from rest_framework import serializers

from .models import Booking, Destination, PanoramaScene, Review, VRTour
from .services import create_booking


class DestinationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Destination
        fields = ("id", "name", "country", "region", "description", "latitude", "longitude", "cover")


class VRTourListSerializer(serializers.ModelSerializer):
    destination = serializers.CharField(source="destination.name", read_only=True)
    guide = serializers.CharField(source="guide.username", read_only=True)
    tags = serializers.SlugRelatedField(many=True, read_only=True, slug_field="slug")
    avg_rating = serializers.FloatField(read_only=True)
    scenes_count = serializers.IntegerField(read_only=True)

    class Meta:
        model = VRTour
        fields = ("id", "title", "slug", "destination", "guide", "tags", "duration_minutes",
                  "price", "avg_rating", "scenes_count")


class PanoramaSceneSerializer(serializers.ModelSerializer):
    panorama_url = serializers.SerializerMethodField()

    class Meta:
        model = PanoramaScene
        fields = ("id", "title", "description", "order", "panorama_url", "hotspots", "is_demo")

    def get_panorama_url(self, scene):
        request = self.context.get("request")
        return request.build_absolute_uri(scene.panorama) if request else scene.panorama


class ReviewSerializer(serializers.ModelSerializer):
    author = serializers.CharField(source="user.username", read_only=True)

    class Meta:
        model = Review
        fields = ("id", "author", "rating", "comment", "created_at")


class VRTourDetailSerializer(serializers.ModelSerializer):
    destination = DestinationSerializer(read_only=True)
    guide = serializers.CharField(source="guide.username", read_only=True)
    tags = serializers.SlugRelatedField(many=True, read_only=True, slug_field="slug")
    avg_rating = serializers.FloatField(read_only=True)
    scenes_count = serializers.IntegerField(read_only=True)
    scenes = PanoramaSceneSerializer(many=True, read_only=True)
    reviews = ReviewSerializer(many=True, read_only=True)

    class Meta:
        model = VRTour
        fields = VRTourListSerializer.Meta.fields + (
            "description", "is_published", "created_at", "scenes", "reviews",
        )


class VRTourWriteSerializer(serializers.ModelSerializer):
    guide = serializers.PrimaryKeyRelatedField(read_only=True)

    class Meta:
        model = VRTour
        fields = ("id", "title", "slug", "description", "destination", "guide", "tags",
                  "duration_minutes", "price", "is_published", "created_at")


class BookingSerializer(serializers.ModelSerializer):
    tour = serializers.PrimaryKeyRelatedField(queryset=VRTour.objects.filter(is_published=True))
    vr_code = serializers.SerializerMethodField()

    class Meta:
        model = Booking
        fields = ("id", "user", "tour", "scheduled_at", "status", "vr_code", "created_at")
        read_only_fields = ("user", "status", "created_at")

    def get_vr_code(self, booking):
        if booking.status == Booking.Status.CONFIRMED:
            return booking.vr_code
        return None

    def create(self, validated_data):
        return create_booking(**validated_data)
