from datetime import timedelta
from uuid import UUID, uuid4

from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    ValidationError,
)

from goa_runtime.notifications import emit_notification

from api.dependencies import (
    get_community_access,
    get_messaging_permission,
    get_party_access,
)
from api.live import notify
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
        sync_admissions(thread, get_party_access(caller, thread.listing_id))
    elif thread.community_id is not None:
        access = get_community_access(caller, thread.community_id)
        thread.authorized_members = [UUID(user) for user in access["member_ids"]]
        thread.community_name = access.get("name")
    elif caller.user_id not in (thread.first_user_id, thread.second_user_id):
        raise NotFound("Conversation not found.")
    return thread


def open_party_conversation(caller, listing_id):
    party = get_party_access(caller, listing_id)
    thread, _created = Conversation.objects.get_or_create(listing_id=listing_id)
    sync_admissions(thread, party)
    return thread, party


def open_community_conversation(caller, community_id):
    access = get_community_access(caller, community_id)
    thread, _created = Conversation.objects.get_or_create(community_id=community_id)
    thread.authorized_members = [UUID(user) for user in access["member_ids"]]
    thread.community_name = access.get("name")
    return thread, access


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
    payload=None,
):
    if conversation.listing_id is None and conversation.community_id is None:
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

        created_at = next_timestamp(history)
        message = history.create(
            conversation=thread,
            sender_user_id=caller.user_id,
            client_message_id=client_message_id,
            body=body,
            kind=kind,
            payload=payload,
            created_at=created_at,
        )
        notify(
            audience(conversation),
            type="message",
            conversation_id=thread.pk,
            message_id=message.pk,
        )
        notify_message(caller.user_id, conversation, message)
        return message, True


def notify_message(sender_id, thread, message):
    if message.kind == Message.Kind.JOIN:
        return
    kind = "PLAN" if message.kind == Message.Kind.PLAN_CARD else "MESSAGE"
    preview = (message.body or "")[:120]
    payload = {
        "conversation_id": str(thread.pk),
        "preview": preview,
    }
    if thread.listing_id is not None:
        payload["listing_id"] = str(thread.listing_id)
    if thread.community_id is not None:
        payload["community_id"] = str(thread.community_id)
        payload["title"] = getattr(thread, "community_name", None) or payload.get(
            "title"
        )
    if message.kind == Message.Kind.PLAN_CARD and message.payload:
        payload["title"] = message.payload.get("title") or preview
        if message.payload.get("place"):
            payload["place"] = message.payload["place"]
    for user_id in audience(thread):
        if user_id == sender_id:
            continue
        emit_notification(
            recipient_user_id=user_id,
            actor_user_id=sender_id,
            kind=kind,
            subject_id=thread.pk,
            dedupe_key=f"message:{message.pk}:{user_id}",
            payload=payload,
        )


def audience(thread):
    if thread.listing_id is None and thread.community_id is None:
        return [thread.first_user_id, thread.second_user_id]
    return thread.authorized_members


def sync_admissions(thread, party):
    # Discovery is the source of truth. Replay missed approvals even after Redis downtime.
    thread.authorized_members = [UUID(user) for user in party["member_ids"]]
    events = party.get("admissions", [])
    if not events or thread.message_set.filter(admission_id=events[-1]["id"]).exists():
        return
    with transaction.atomic():
        locked = Conversation.objects.select_for_update().get(pk=thread.pk)
        applied = set(
            locked.message_set.exclude(admission_id=None).values_list(
                "admission_id", flat=True
            )
        )
        for event in events:
            if UUID(event["id"]) in applied:
                continue
            item = locked.message_set.create(
                sender_user_id=event["user_id"],
                client_message_id=uuid4(),
                admission_id=event["id"],
                kind=Message.Kind.JOIN,
                body="joined the group",
                created_at=next_timestamp(locked.message_set),
            )
            notify(
                audience(thread),
                type="message",
                conversation_id=thread.pk,
                message_id=item.pk,
            )


def next_timestamp(history):
    latest_at = (
        history.order_by("-created_at", "-id")
        .values_list("created_at", flat=True)
        .first()
    )
    created_at = timezone.now()
    if latest_at is not None:
        created_at = max(created_at, latest_at + timedelta(microseconds=1))
    return created_at
