from django.conf import settings
from django.utils.crypto import constant_time_compare
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from api.dependencies import DependencyUnavailable, get_caller
from api.serializers import (
    CommunityAccessResponse,
    CommunityNameRequest,
    CommunityResponse,
    DecisionRequest,
    NotificationInboxResponse,
    NotificationIngestRequest,
    NotificationResponse,
    PeerRequest,
    PermissionResponse,
    RelationshipResponse,
)
from api.services import communities as groups
from api.services import notifications as notices
from api.services import relationships as service

BEARER = [{"bearerAuth": []}]


@extend_schema(methods=["GET"], auth=BEARER, responses=RelationshipResponse(many=True))
@extend_schema(
    methods=["POST"],
    auth=BEARER,
    request=PeerRequest,
    responses={200: RelationshipResponse, 201: RelationshipResponse},
)
@api_view(["GET", "POST"])
def relationships(request):
    caller = get_caller(request)
    context = {"user_id": caller.user_id}
    if request.method == "GET":
        records = service.visible_relationships(caller.user_id)
        return Response(RelationshipResponse(records, many=True, context=context).data)

    payload = PeerRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    record, created = service.request_friendship(
        caller, payload.validated_data["peer_user_id"]
    )
    return Response(
        RelationshipResponse(record, context=context).data,
        status=201 if created else 200,
    )


@extend_schema(auth=BEARER, request=DecisionRequest, responses=RelationshipResponse)
@api_view(["POST"])
def decide(request, relationship_id):
    caller = get_caller(request)
    payload = DecisionRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    record = service.decide_friendship(
        caller.user_id, relationship_id, payload.validated_data["accept"]
    )
    return Response(
        RelationshipResponse(record, context={"user_id": caller.user_id}).data
    )


@extend_schema(auth=BEARER, request=None, responses={204: None})
@api_view(["PUT", "DELETE"])
def block(request, peer_id):
    service.set_blocked(get_caller(request), peer_id, blocked=request.method == "PUT")
    return Response(status=204)


@extend_schema(
    auth=[{"bearerAuth": [], "messagingKey": []}], responses=PermissionResponse
)
@api_view(["GET"])
def messaging_permission(request, peer_id):
    key = settings.SOCIAL_MESSAGING_KEY
    if not key:
        raise DependencyUnavailable("Messaging integration is unavailable.")
    if not constant_time_compare(key, request.headers.get("X-Messaging-Key", "")):
        raise PermissionDenied("Messaging service credentials are required.")
    caller = get_caller(request)
    return Response(service.messaging_permission(caller.user_id, peer_id))


@extend_schema(methods=["GET"], auth=BEARER, responses=CommunityResponse(many=True))
@extend_schema(
    methods=["POST"],
    auth=BEARER,
    request=CommunityNameRequest,
    responses={201: CommunityResponse},
)
@api_view(["GET", "POST"])
def communities(request):
    caller = get_caller(request)
    if request.method == "GET":
        return Response(
            CommunityResponse(groups.list_communities(caller.user_id), many=True).data
        )
    payload = CommunityNameRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    community = groups.create_community(caller, payload.validated_data["name"])
    return Response(CommunityResponse(community).data, status=201)


@extend_schema(
    auth=[{"bearerAuth": [], "messagingKey": []}],
    responses=CommunityAccessResponse,
)
@api_view(["GET"])
def community_messaging_access(request, community_id):
    key = settings.SOCIAL_MESSAGING_KEY
    if not key:
        raise DependencyUnavailable("Messaging integration is unavailable.")
    if not constant_time_compare(key, request.headers.get("X-Messaging-Key", "")):
        raise PermissionDenied("Messaging service credentials are required.")
    return Response(groups.community_access(get_caller(request).user_id, community_id))


@extend_schema(auth=BEARER, responses=CommunityResponse)
@api_view(["GET"])
def community_detail(request, community_id):
    caller = get_caller(request)
    return Response(
        CommunityResponse(groups.get_community(caller.user_id, community_id)).data
    )


@extend_schema(
    auth=BEARER,
    request=PeerRequest,
    responses={200: CommunityResponse, 201: CommunityResponse},
)
@api_view(["POST"])
def community_members(request, community_id):
    caller = get_caller(request)
    payload = PeerRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    community, created = groups.add_member(
        caller, community_id, payload.validated_data["peer_user_id"]
    )
    return Response(CommunityResponse(community).data, status=201 if created else 200)


@extend_schema(auth=BEARER, request=None, responses={204: None})
@api_view(["POST"])
def community_leave(request, community_id):
    groups.leave_community(get_caller(request).user_id, community_id)
    return Response(status=204)


def _ingest_key(request):
    key = settings.NOTIFICATION_INGEST_KEY
    if not key:
        raise DependencyUnavailable("Notification ingest is unavailable.")
    if not constant_time_compare(key, request.headers.get("X-Notification-Key", "")):
        raise PermissionDenied("Notification ingest credentials are required.")


@extend_schema(auth=BEARER, responses=NotificationInboxResponse)
@api_view(["GET"])
def notifications(request):
    caller = get_caller(request)
    before = request.query_params.get("before")
    unread, items = notices.inbox(caller.user_id, before=before)
    return Response(
        {
            "unread": unread,
            "items": NotificationResponse(items, many=True).data,
        }
    )


@extend_schema(auth=BEARER, request=None, responses=NotificationResponse)
@api_view(["POST"])
def notification_read(request, notification_id):
    caller = get_caller(request)
    item = notices.mark_read(caller.user_id, notification_id)
    return Response(NotificationResponse(item).data)


@extend_schema(auth=BEARER, request=None, responses={204: None})
@api_view(["POST"])
def notifications_read_all(request):
    notices.mark_all_read(get_caller(request).user_id)
    return Response(status=204)


@extend_schema(
    auth=[{"notificationKey": []}],
    request=NotificationIngestRequest,
    responses={
        200: NotificationResponse,
        201: NotificationResponse,
        204: None,
    },
)
@api_view(["POST"])
def notification_ingest(request):
    _ingest_key(request)
    payload = NotificationIngestRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    item, created = notices.record(**payload.validated_data)
    if item is None:
        return Response(status=204)
    return Response(NotificationResponse(item).data, status=201 if created else 200)
