from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework.exceptions import NotFound

from api.conversations.service import (
    open_community_conversation,
    open_party_conversation,
)
from api.dependencies import (
    DependencyUnavailable,
    accessible_communities,
    accessible_parties,
)
from api.live import notify
from api.models import Conversation, Message, Receipt


def inbox_for(caller):
    """Resolve current party access through Discovery. DMs still work during an outage."""
    available = True
    try:
        approved = accessible_parties(caller)
        parties = set(approved)
        applied = set(
            Message.objects.filter(
                admission_id__in=[i for i in approved.values() if i]
            ).values_list("admission_id", flat=True)
        )
        for listing_id, event in approved.items():
            if event and event not in applied:
                try:
                    open_party_conversation(caller, listing_id)
                except NotFound:
                    # A guest may have left since the list was fetched.
                    parties.discard(listing_id)
    except DependencyUnavailable:
        parties = set()
        available = False

    communities = set()
    communities_available = True
    try:
        communities = accessible_communities(caller)
        for community_id in communities:
            if not Conversation.objects.filter(community_id=community_id).exists():
                try:
                    open_community_conversation(caller, community_id)
                except NotFound:
                    communities.discard(community_id)
    except DependencyUnavailable:
        communities = set()
        communities_available = False

    threads = Conversation.objects.filter(
        Q(first_user_id=caller.user_id)
        | Q(second_user_id=caller.user_id)
        | Q(listing_id__in=parties)
        | Q(community_id__in=communities)
    )
    latest = Message.objects.filter(conversation_id=OuterRef("pk")).order_by(
        "-created_at", "-id"
    )
    threads = list(threads.annotate(last_id=Subquery(latest.values("id")[:1])))
    last = Message.objects.in_bulk([t.last_id for t in threads if t.last_id])
    counts = {
        r["conversation_id"]: r
        for r in incoming(caller.user_id)
        .filter(conversation_id__in=[t.pk for t in threads], seen=False)
        .values("conversation_id")
        .annotate(unread=Count("id"), pending=Count("id", filter=Q(received=False)))
    }
    return {
        "parties_available": available,
        "communities_available": communities_available,
        "threads": [
            {
                "id": t.pk,
                "listing_id": t.listing_id,
                "community_id": t.community_id,
                "last_message": last.get(t.last_id),
                "unread": counts[t.pk]["unread"] if t.pk in counts else 0,
                "pending": counts[t.pk]["pending"] if t.pk in counts else 0,
            }
            for t in threads
        ],
    }


def incoming(user_id):
    receipts = Receipt.objects.filter(user_id=user_id, message_id=OuterRef("pk"))
    return Message.objects.exclude(sender_user_id=user_id).annotate(
        received=Exists(receipts), seen=Exists(receipts.filter(read_at__isnull=False))
    )


@transaction.atomic
def acknowledge(thread, user_id, ids, *, read):
    # Lock in a stable order. Concurrent retries (including other tabs) only advance state.
    messages = list(
        thread.message_set.select_for_update()
        .filter(pk__in=ids)
        .exclude(sender_user_id=user_id)
        .order_by("pk")
    )
    if len(messages) != len(set(ids)):
        raise NotFound("Message not found.")
    now = timezone.now()
    existing = Receipt.objects.filter(message__in=messages, user_id=user_id)
    old = set(existing.values_list("message_id", flat=True))
    new = [
        Receipt(message=m, user_id=user_id, delivered_at=now)
        for m in messages
        if m.pk not in old
    ]
    Receipt.objects.bulk_create(new)
    changed = existing.filter(read_at=None).update(read_at=now) if read else 0
    if new or changed:
        notify(
            {user_id, *(m.sender_user_id for m in messages)},
            type="receipt",
            conversation_id=thread.pk,
        )
