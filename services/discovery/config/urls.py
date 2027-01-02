from django.conf import settings
from django.contrib import admin
from django.urls import path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from api.views import (
    feed,
    health,
    listing_close,
    listing_create,
    listing_image,
    listing_item,
    location,
    nearby,
    profile_listings,
    ready,
)

from api.views.parties import (
    decide_join_request,
    join_requests,
    parties,
    party_access,
    leave_party,
)

urlpatterns = [
    path("api/v1/discovery/parties", parties),
    path("api/v1/discovery/listings/<uuid:listing_id>/party", party_access),
    path("api/v1/discovery/listings/<uuid:listing_id>/join-requests", join_requests),
    path(
        "api/v1/discovery/listings/<uuid:listing_id>/join-requests/<uuid:request_id>/decision",
        decide_join_request,
    ),
    path(
        "api/v1/discovery/listings/<uuid:listing_id>/join-requests/<uuid:request_id>",
        leave_party,
    ),
    path("admin/", admin.site.urls),
    path("api/v1/health", health, name="health"),
    path("api/v1/ready", ready, name="ready"),
    path("api/v1/discovery/feed", feed, name="discovery-feed"),
    path("api/v1/discovery/nearby", nearby, name="discovery-nearby"),
    path("api/v1/discovery/location", location, name="discovery-location"),
    path("api/v1/discovery/listings", listing_create, name="discovery-listing-create"),
    path(
        "api/v1/discovery/profiles/<uuid:user_id>/listings",
        profile_listings,
        name="discovery-profile-listings",
    ),
    path(
        "api/v1/discovery/listings/<uuid:listing_id>",
        listing_item,
        name="discovery-listing",
    ),
    path(
        "api/v1/discovery/listings/<uuid:listing_id>/image",
        listing_image,
        name="discovery-listing-image",
    ),
    path(
        "api/v1/discovery/listings/<uuid:listing_id>/close",
        listing_close,
        name="discovery-listing-close",
    ),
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
