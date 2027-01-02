from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.response import Response

from api.conversations.delivery import acknowledge, inbox_for, incoming
from api.conversations.service import conversation_for, audience
from api.dependencies import get_caller, get_messaging_permission
from api.live import online_members
from api.models import Receipt
from api.views.conversations import MessageResponse

BEARER = [{"bearerAuth": []}]


class ThreadSummary(serializers.Serializer):
    id = serializers.UUIDField()
    listing_id = serializers.UUIDField(allow_null=True)
    community_id = serializers.UUIDField(allow_null=True)
    unread = serializers.IntegerField()
    pending = serializers.IntegerField()
    last_message = MessageResponse(allow_null=True)


class InboxResponse(serializers.Serializer):
    parties_available = serializers.BooleanField()
    communities_available = serializers.BooleanField()
    threads = ThreadSummary(many=True)


class ReceiptQuery(serializers.Serializer):
    message_id = serializers.ListField(
        child=serializers.UUIDField(), max_length=100, required=False
    )


class Confirmation(serializers.Serializer):
    message_ids = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False, max_length=100
    )
    state = serializers.ChoiceField(choices=["delivered", "read"])


class ReceiptResponse(serializers.Serializer):
    message_id = serializers.UUIDField()
    user_id = serializers.UUIDField()
    delivered_at = serializers.DateTimeField()
    read_at = serializers.DateTimeField(allow_null=True)


class ThreadStatus(serializers.Serializer):
    online = serializers.ListField(child=serializers.UUIDField(), allow_null=True)
    receipts = ReceiptResponse(many=True)


@extend_schema(auth=BEARER, responses=InboxResponse)
@api_view(["GET"])
def inbox(request):
    return Response(InboxResponse(inbox_for(get_caller(request))).data)


@extend_schema(auth=BEARER, responses=MessageResponse(many=True))
@api_view(["GET"])
def pending(request, conversation_id):
    caller = get_caller(request)
    thread = conversation_for(caller, conversation_id)
    messages = (
        incoming(caller.user_id)
        .filter(conversation=thread, received=False)
        .order_by("created_at", "id")[:50]
    )
    return Response(MessageResponse(messages, many=True).data)


@extend_schema(
    methods=["GET"], auth=BEARER, parameters=[ReceiptQuery], responses=ThreadStatus
)
@extend_schema(
    methods=["POST"], auth=BEARER, request=Confirmation, responses={204: None}
)
@api_view(["GET", "POST"])
def receipts(request, conversation_id):
    caller = get_caller(request)
    thread = conversation_for(caller, conversation_id)
    if request.method == "POST":
        body = Confirmation(data=request.data)
        body.is_valid(raise_exception=True)
        acknowledge(
            thread,
            caller.user_id,
            body.validated_data["message_ids"],
            read=body.validated_data["state"] == "read",
        )
        return Response(status=204)

    query = ReceiptQuery(data=request.query_params)
    query.is_valid(raise_exception=True)
    ids = query.validated_data.get("message_id", [])
    peers = [user for user in audience(thread) if user != caller.user_id]
    if thread.listing_id is None and thread.community_id is None:
        permission = get_messaging_permission(caller, peers[0])
        if permission.blocked or not permission.are_friends:
            return Response({"online": None, "receipts": []})
    rows = Receipt.objects.filter(
        message__conversation=thread,
        message__sender_user_id=caller.user_id,
        message_id__in=ids,
        user_id__in=peers,
    )
    return Response(
        ThreadStatus({"online": online_members(peers), "receipts": rows}).data
    )
