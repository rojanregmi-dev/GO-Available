from django.conf import settings
from django.utils.crypto import constant_time_compare
from drf_spectacular.utils import extend_schema
from rest_framework.decorators import api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from api.dependencies import DependencyUnavailable, get_caller
from api.serializers import (
    DecisionRequest,
    PeerRequest,
    PermissionResponse,
    RelationshipResponse,
)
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
