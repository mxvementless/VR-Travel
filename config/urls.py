from django.conf import settings
from django.contrib import admin
from django.contrib.auth.views import LoginView, LogoutView
from django.urls import include, path, re_path
from django.views.static import serve

from tours.api_views import TokenView
from tours.views import HealthView, HubView, SignUpView

urlpatterns = [
    path("", HubView.as_view(), name="hub"),
    path("health/", HealthView.as_view(), name="health"),
    path("admin/", admin.site.urls),
    path("accounts/login/", LoginView.as_view(), name="login"),
    path("accounts/logout/", LogoutView.as_view(), name="logout"),
    path("accounts/register/", SignUpView.as_view(), name="register"),
    path("api/auth/token/", TokenView.as_view(), name="api-token"),
    path("api-auth/", include("rest_framework.urls")),
    path("api/", include("tours.api_urls")),
    path("", include("tours.urls")),
]
if settings.DEMO_MODE:
    urlpatterns += [re_path(r"^media/(?P<path>.+)$", serve, {"document_root": settings.MEDIA_ROOT})]
