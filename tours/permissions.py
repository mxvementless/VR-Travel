from django.db.models import Q
from rest_framework.permissions import SAFE_METHODS, BasePermission


def can_add_tour(user):
    return user.is_authenticated and (user.is_staff or user.has_perm("tours.add_vrtour"))


def can_manage_tour(user, tour):
    return user.is_authenticated and (user.is_staff or user.pk == tour.guide_id)


def tour_visibility(user):
    if user.is_staff:
        return Q()
    if user.is_authenticated:
        return Q(is_published=True) | Q(guide=user)
    return Q(is_published=True)


class IsGuideOrAdminOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return True
        if view.action == "create":
            return can_add_tour(request.user)
        return request.user.is_authenticated

    def has_object_permission(self, request, view, obj):
        return request.method in SAFE_METHODS or can_manage_tour(request.user, obj)
