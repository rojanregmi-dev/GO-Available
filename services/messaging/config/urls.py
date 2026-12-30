from django.urls import path

from api.views.conversations import conversations, messages, party_conversation, plans
from api.views.delivery import inbox, pending, receipts
from api.views.health import health, ready

urlpatterns = [
    path("api/v1/messaging/inbox", inbox),
    path("api/v1/messaging/conversations/<uuid:conversation_id>/pending", pending),
    path("api/v1/messaging/conversations/<uuid:conversation_id>/receipts", receipts),
    path("api/v1/health", health),
    path("api/v1/ready", ready),
    path("api/v1/messaging/conversations", conversations),
    path("api/v1/messaging/conversations/<uuid:conversation_id>/messages", messages),
    path("api/v1/messaging/conversations/<uuid:conversation_id>/plans", plans),
    path("api/v1/messaging/parties/<uuid:listing_id>/conversation", party_conversation),
]
