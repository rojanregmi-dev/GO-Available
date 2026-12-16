from django.urls import path

from api.health import health, ready
from api.views import block, decide, messaging_permission, relationships

urlpatterns = [
    path("api/v1/health", health),
    path("api/v1/ready", ready),
    path("api/v1/social/relationships", relationships),
    path("api/v1/social/relationships/<uuid:relationship_id>/decision", decide),
    path("api/v1/social/blocks/<uuid:peer_id>", block),
    path("api/v1/social/messaging-permission/<uuid:peer_id>", messaging_permission),
]
