from django.conf import settings
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, PermissionRequiredMixin
from django.contrib.auth.views import redirect_to_login
from django.db import DatabaseError, connections
from django.db.models.deletion import ProtectedError
from django.http import FileResponse, JsonResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.utils.decorators import method_decorator
from django.views import View
from django.views.decorators.cache import never_cache
from django.views.generic import CreateView, DeleteView, DetailView, FormView, ListView, UpdateView

from .forms import BookingForm, CatalogFilterForm, ReviewForm, SignUpForm, TourForm
from .models import Booking, Review, VRTour
from .permissions import can_add_tour, can_manage_tour, tour_visibility
from .services import cancel_booking, catalog_ids, create_booking, filter_tours, tour_cards, tour_detail


class HubView(View):
    def get(self, request):
        return FileResponse((settings.BASE_DIR / "index.html").open("rb"),
                            content_type="text/html; charset=utf-8")


class TourListView(ListView):
    template_name = "tours/catalog.html"
    context_object_name = "tours"
    paginate_by = 9

    def get_queryset(self):
        self.filters = CatalogFilterForm(self.request.GET)
        if not self.filters.is_valid():
            return VRTour.objects.none()
        data = self.filters.cleaned_data
        query = data["q"]
        tag = data["tag"]
        destination = data["destination"]
        queryset = VRTour.objects.filter(is_published=True)
        if not (query or tag or destination):
            queryset = queryset.filter(pk__in=catalog_ids())
        return tour_cards(filter_tours(
            queryset, query, tag.slug if tag else "", destination.pk if destination else None,
        ))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context.update(filters=self.filters, can_add=can_add_tour(self.request.user))
        return context


class GuideTourListView(LoginRequiredMixin, ListView):
    template_name = "tours/guide.html"
    context_object_name = "tours"
    paginate_by = 20

    def get_queryset(self):
        queryset = tour_cards()
        if self.request.user.is_staff:
            return queryset
        return queryset.filter(guide=self.request.user)


class TourDetailView(DetailView):
    template_name = "tours/detail.html"
    context_object_name = "tour"

    def get_queryset(self):
        return tour_detail(VRTour.objects.filter(tour_visibility(self.request.user)))

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        scenes = list(self.object.scenes.all())
        scene_by_order = {scene.order: str(scene.pk) for scene in scenes}
        context.update(
            can_manage=can_manage_tour(self.request.user, self.object),
            scenes=scenes,
            scenes_data={
                str(scene.pk): {
                    "title": scene.title,
                    "type": "equirectangular",
                    "panorama": scene.panorama,
                    "hotSpots": [
                        {"pitch": spot["pitch"], "yaw": spot["yaw"], "text": spot["text"],
                         "type": "scene", "sceneId": scene_by_order[spot["target_order"]]}
                        for spot in scene.hotspots if spot["target_order"] in scene_by_order
                    ],
                }
                for scene in scenes
            },
        )
        return context


class TourCreateView(LoginRequiredMixin, PermissionRequiredMixin, CreateView):
    model = VRTour
    form_class = TourForm
    template_name = "tours/form.html"
    extra_context = {"title": "Новая экскурсия", "submit": "Создать"}
    permission_required = "tours.add_vrtour"

    def has_permission(self):
        return self.request.user.is_staff or super().has_permission()

    def form_valid(self, form):
        form.instance.guide = self.request.user
        return super().form_valid(form)


class ManagedTourMixin(LoginRequiredMixin):
    model = VRTour

    def get_queryset(self):
        queryset = super().get_queryset()
        if self.request.user.is_staff:
            return queryset
        return queryset.filter(guide=self.request.user)


class TourUpdateView(ManagedTourMixin, UpdateView):
    form_class = TourForm
    template_name = "tours/form.html"
    extra_context = {"title": "Редактирование экскурсии", "submit": "Сохранить"}


class TourDeleteView(ManagedTourMixin, DeleteView):
    template_name = "tours/delete.html"
    success_url = reverse_lazy("tours:guide")

    def form_valid(self, form):
        try:
            return super().form_valid(form)
        except ProtectedError:
            messages.error(self.request, "У экскурсии есть бронирования. Снимите её с публикации.")
            return redirect(self.object)


class PublishedTourFormView(LoginRequiredMixin, FormView):
    template_name = "tours/form.html"

    def get_context_data(self, **kwargs):
        return super().get_context_data(tour=self.tour, **kwargs)

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return redirect_to_login(request.get_full_path())
        self.tour = get_object_or_404(VRTour, slug=kwargs["slug"], is_published=True)
        return super().dispatch(request, *args, **kwargs)


class BookingCreateView(PublishedTourFormView):
    form_class = BookingForm
    extra_context = {"title": "Бронирование сеанса", "submit": "Забронировать"}

    def form_valid(self, form):
        booking = create_booking(
            user=self.request.user, tour=self.tour, scheduled_at=form.cleaned_data["scheduled_at"],
        )
        return redirect(booking)


@method_decorator(never_cache, name="dispatch")
class OwnBookingsMixin(LoginRequiredMixin):
    def get_queryset(self):
        return Booking.objects.filter(user=self.request.user).select_related("tour")


class BookingListView(OwnBookingsMixin, ListView):
    template_name = "tours/bookings.html"
    context_object_name = "bookings"
    paginate_by = 12


class BookingDetailView(OwnBookingsMixin, DetailView):
    template_name = "tours/booking.html"
    context_object_name = "booking"


class BookingCancelView(OwnBookingsMixin, View):
    def post(self, request, pk):
        booking = get_object_or_404(self.get_queryset(), pk=pk)
        if cancel_booking(booking=booking):
            messages.success(request, "Бронирование отменено.")
        return redirect(booking)


class ReviewCreateView(PublishedTourFormView):
    form_class = ReviewForm
    extra_context = {"title": "Отзыв об экскурсии", "submit": "Опубликовать отзыв"}

    def form_valid(self, form):
        _, created = Review.objects.get_or_create(
            user=self.request.user, tour=self.tour, defaults=form.cleaned_data,
        )
        if not created:
            form.add_error(None, "Вы уже оставили отзыв об этой экскурсии.")
            return self.form_invalid(form)
        messages.success(self.request, "Отзыв опубликован.")
        return redirect(self.tour)


class SignUpView(CreateView):
    form_class = SignUpForm
    template_name = "tours/form.html"
    extra_context = {"title": "Регистрация", "submit": "Зарегистрироваться"}
    success_url = reverse_lazy("login")


class BookingStatusView(OwnBookingsMixin, View):
    def get(self, request, pk):
        booking = get_object_or_404(self.get_queryset(), pk=pk)
        response = JsonResponse({"status": booking.status})
        response["Cache-Control"] = "private, no-store"
        return response


class HealthView(View):
    def get(self, request):
        from django.core.cache import cache
        try:
            with connections["default"].cursor() as cursor:
                cursor.execute("SELECT 1")
            cache.set("vr_travel:health", "ok", timeout=10)
            healthy = cache.get("vr_travel:health") == "ok"
        except (DatabaseError, OSError, RuntimeError):
            healthy = False
        return JsonResponse({"ready": healthy}, status=200 if healthy else 503)
