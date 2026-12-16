from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    ValidationError,
)

from api.dependencies import get_messaging_permission, get_party_access
from api.models import Conversation, Message


class MessageConflict(APIException):
    status_code = 409
    default_detail = "This client message ID was already used with different content."


def conversations_for(user_id):
    return Conversation.objects.filter(
        Q(first_user_id=user_id) | Q(second_user_id=user_id)
    )


def conversation_for(caller, conversation_id):
    thread = Conversation.objects.filter(pk=conversation_id).first()
    if thread is None:
        raise NotFound("Conversation not found.")
    if thread.listing_id is not None:
        get_party_access(caller, thread.listing_id)
    elif caller.user_id not in (thread.first_user_id, thread.second_user_id):
        raise NotFound("Conversation not found.")
    return thread


def open_party_conversation(caller, listing_id):
    party = get_party_access(caller, listing_id)
    thread, _created = Conversation.objects.get_or_create(listing_id=listing_id)
    return thread, party


def open_conversation(caller, peer_id):
    if caller.user_id == peer_id:
        raise ValidationError({"peer_user_id": "Choose another GO A user."})
    permission = get_messaging_permission(caller, peer_id)
    if permission.blocked or not permission.are_friends:
        raise PermissionDenied("You cannot open a conversation with this user.")
    first, second = sorted((caller.user_id, peer_id))
    return Conversation.objects.get_or_create(
        first_user_id=first, second_user_id=second
    )


def page_before(records, *, before, limit):
    if before is not None:
        cursor = records.filter(pk=before).first()
        if cursor is None:
            raise NotFound("History cursor not found.")
        records = records.filter(
            Q(created_at__lt=cursor.created_at)
            | Q(created_at=cursor.created_at, id__lt=cursor.pk)
        )
    return records.order_by("-created_at", "-id")[:limit]


def send_message(
    caller,
    conversation,
    *,
    client_message_id,
    body,
    kind=Message.Kind.TEXT,
    payload=None
):
    if conversation.listing_id is None:
        peer_id = conversation.other_participant(caller.user_id)
        if get_messaging_permission(caller, peer_id).blocked:
            raise PermissionDenied("You cannot send a message in this conversation.")

    with transaction.atomic():
        # Keep one thread's timestamps in commit order, as in GO AVI.
        thread = Conversation.objects.select_for_update().get(pk=conversation.pk)
        history = Message.objects.filter(conversation=thread)
        prior = history.filter(
            sender_user_id=caller.user_id, client_message_id=client_message_id
        ).first()
        if prior is not None:
            if (prior.body, prior.kind, prior.payload) != (body, kind, payload):
                raise MessageConflict()
            return prior, False

        latest_at = (
            history.order_by("-created_at", "-id")
            .values_list("created_at", flat=True)
            .first()
        )
        created_at = timezone.now()
        if latest_at is not None:
            created_at = max(created_at, latest_at + timedelta(microseconds=1))
        message = history.create(
            conversation=thread,
            sender_user_id=caller.user_id,
            client_message_id=client_message_id,
            body=body,
            kind=kind,
            payload=payload,
            created_at=created_at,
        )
        return message, True
