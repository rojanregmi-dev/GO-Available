"""
URL configuration for config project.

The `urlpatterns` list routes URLs to views. For more information please see:
    https://docs.djangoproject.com/en/5.2/topics/http/urls/
Examples:
Function views
    1. Add an import:  from my_app import views
    2. Add a URL to urlpatterns:  path('', views.home, name='home')
Class-based views
    1. Add an import:  from other_app.views import Home
    2. Add a URL to urlpatterns:  path('', Home.as_view(), name='home')
Including another URLconf
    1. Import the include() function: from django.urls import include, path
    2. Add a URL to urlpatterns:  path('blog/', include('blog.urls'))
"""

from django.contrib import admin
from django.conf import settings
from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from api.views import create_account, health, me, ready
from api.views.account_avatar import avatar_image, upload_avatar
from api.views.account_calendar import calendar, calendar_entry
from api.views.account_people import people

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/v1/health", health, name="health"),
    path("api/v1/ready", ready, name="ready"),
    path("api/v1/account/me", me, name="account-me"),
    path("api/v1/account/me/avatar", upload_avatar, name="account-avatar-upload"),
    path(
        "api/v1/account/avatars/<uuid:user_id>",
        avatar_image,
        name="account-avatar-image",
    ),
    path("api/v1/account/calendar", calendar, name="account-calendar"),
    path(
        "api/v1/account/calendar/<uuid:entry_id>",
        calendar_entry,
        name="account-calendar-entry",
    ),
    path("api/v1/account", create_account, name="account-create"),
    path("api/v1/account/people", people, name="account-people"),
]

if settings.ENABLE_API_DOCS:
    urlpatterns += [
        path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
        path(
            "api/docs/",
            SpectacularSwaggerView.as_view(url_name="schema"),
            name="swagger-ui",
        ),
    ]
