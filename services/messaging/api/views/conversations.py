from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.conversations.chat_tools import create_plan
from api.conversations.domain import normalize_body
from api.conversations.service import (
    conversation_for,
    conversations_for,
    open_conversation,
    open_community_conversation,
    open_party_conversation,
    page_before,
    send_message,
)
from api.dependencies import get_caller
from api.models import Message


class ConversationResponse(serializers.Serializer):
    id = serializers.UUIDField()
    first_user_id = serializers.UUIDField()
    second_user_id = serializers.UUIDField()
    created_at = serializers.DateTimeField()


class PlanCardPayload(serializers.Serializer):
    title = serializers.CharField(max_length=200)
    planned_at = serializers.DateTimeField(allow_null=True)
    place = serializers.CharField(max_length=200, allow_null=True)


class MessageResponse(serializers.Serializer):
    id = serializers.UUIDField()
    conversation_id = serializers.UUIDField()
    sender_user_id = serializers.UUIDField()
    client_message_id = serializers.UUIDField()
    body = serializers.CharField()
    kind = serializers.ChoiceField(choices=Message.Kind.choices)
    payload = PlanCardPayload(allow_null=True)
    created_at = serializers.DateTimeField()


class OpenConversationRequest(serializers.Serializer):
    peer_user_id = serializers.UUIDField()


class PartyInfo(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    place = serializers.CharField()
    starts_at = serializers.DateTimeField()
    member_ids = serializers.ListField(child=serializers.UUIDField())


class PartyConversationResponse(serializers.Serializer):
    id = serializers.UUIDField()
    party = PartyInfo()


class CommunityConversationResponse(serializers.Serializer):
    id = serializers.UUIDField()
    community_id = serializers.UUIDField()
    name = serializers.CharField()
    member_ids = serializers.ListField(child=serializers.UUIDField())


class SendMessageRequest(serializers.Serializer):
    client_message_id = serializers.UUIDField()
    body = serializers.CharField(trim_whitespace=False)

    def to_internal_value(self, data):
        if isinstance(data, dict) and "body" in data:
            data = {**data, "body": normalize_body(data["body"])}
        return super().to_internal_value(data)


class HistoryQuery(serializers.Serializer):
    limit = serializers.IntegerField(min_value=1, max_value=200, default=100)
    before = serializers.UUIDField(required=False, default=None)


class CreatePlanRequest(serializers.Serializer):
    client_message_id = serializers.UUIDField()
    title = serializers.CharField(max_length=200)
    planned_at = serializers.DateTimeField(
        required=False, allow_null=True, default=None
    )
    place = serializers.CharField(
        max_length=200, required=False, allow_blank=True, allow_null=True, default=None
    )

    def to_internal_value(self, data):
        if isinstance(data, dict):
            for key in ("title", "place"):
                value = data.get(key)
                if value is not None and not isinstance(value, str):
                    raise serializers.ValidationError({key: "Expected text."})
        return super().to_internal_value(data)


def _page(request, records):
    query = HistoryQuery(data=request.query_params)
    query.is_valid(raise_exception=True)
    return page_before(records, **query.validated_data)


@extend_schema(
    methods=["GET"],
    auth=[{"bearerAuth": []}],
    parameters=[HistoryQuery],
    responses=ConversationResponse(many=True),
)
@extend_schema(
    methods=["POST"],
    auth=[{"bearerAuth": []}],
    request=OpenConversationRequest,
    responses={200: ConversationResponse, 201: ConversationResponse},
)
@api_view(["GET", "POST"])
def conversations(request):
    caller = get_caller(request)
    if request.method == "GET":
        records = _page(request, conversations_for(caller.user_id))
        return Response(ConversationResponse(records, many=True).data)

    payload = OpenConversationRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    conversation, created = open_conversation(
        caller, payload.validated_data["peer_user_id"]
    )
    return Response(
        ConversationResponse(conversation).data, status=201 if created else 200
    )


@extend_schema(
    methods=["GET"],
    auth=[{"bearerAuth": []}],
    parameters=[HistoryQuery],
    responses=MessageResponse(many=True),
)
@extend_schema(
    methods=["POST"],
    auth=[{"bearerAuth": []}],
    request=SendMessageRequest,
    responses={200: MessageResponse, 201: MessageResponse},
)
@api_view(["GET", "POST"])
def messages(request, conversation_id):
    caller = get_caller(request)
    conversation = conversation_for(caller, conversation_id)
    if request.method == "GET":
        records = _page(request, conversation.message_set.all())
        return Response(MessageResponse(records, many=True).data)

    payload = SendMessageRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    message, created = send_message(caller, conversation, **payload.validated_data)
    return Response(MessageResponse(message).data, status=201 if created else 200)


@extend_schema(
    auth=[{"bearerAuth": []}],
    request=CreatePlanRequest,
    responses={200: MessageResponse, 201: MessageResponse},
)
@api_view(["POST"])
def plans(request, conversation_id):
    caller = get_caller(request)
    conversation = conversation_for(caller, conversation_id)
    payload = CreatePlanRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    message, created = create_plan(caller, conversation, **payload.validated_data)
    return Response(MessageResponse(message).data, status=201 if created else 200)


@extend_schema(
    auth=[{"bearerAuth": []}], request=None, responses=PartyConversationResponse
)
@api_view(["POST"])
def party_conversation(request, listing_id):
    thread, party = open_party_conversation(get_caller(request), listing_id)
    return Response(PartyConversationResponse({"id": thread.pk, "party": party}).data)


@extend_schema(
    auth=[{"bearerAuth": []}], request=None, responses=CommunityConversationResponse
)
@api_view(["POST"])
def community_conversation(request, community_id):
    thread, access = open_community_conversation(get_caller(request), community_id)
    return Response(
        CommunityConversationResponse(
            {
                "id": thread.pk,
                "community_id": community_id,
                "name": access["name"],
                "member_ids": access["member_ids"],
            }
        ).data
    )
