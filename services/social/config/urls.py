from django.urls import path

from api.health import health, ready
from api.views import (
    block,
    decide,
    messaging_permission,
    notification_ingest,
    notification_read,
    notifications,
    notifications_read_all,
    relationships,
)

urlpatterns = [
    path("api/v1/health", health),
    path("api/v1/ready", ready),
    path("api/v1/social/relationships", relationships),
    path("api/v1/social/relationships/<uuid:relationship_id>/decision", decide),
    path("api/v1/social/blocks/<uuid:peer_id>", block),
    path("api/v1/social/messaging-permission/<uuid:peer_id>", messaging_permission),
    path("api/v1/social/notifications", notifications),
    path("api/v1/social/notifications/read-all", notifications_read_all),
    path("api/v1/social/notifications/ingest", notification_ingest),
    path("api/v1/social/notifications/<uuid:notification_id>/read", notification_read),
]
