"""Relationship queries and state transitions. Verify peers before locking rows."""

from uuid import uuid4

from django.db import transaction
from django.db.models import Q
from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    ValidationError,
)

from api.dependencies import ensure_peer
from api.models import Relationship
from api.services.notifications import record as record_notification

Status = Relationship.Status


class Conflict(APIException):
    status_code = 409


def _pair(user_id, peer_id):
    if user_id == peer_id:
        raise ValidationError({"peer_user_id": "Choose another GO A user."})
    first, second = sorted((user_id, peer_id))
    return {"first_user_id": first, "second_user_id": second}


def _own_relationships(user_id):
    return Relationship.objects.filter(
        Q(first_user_id=user_id) | Q(second_user_id=user_id)
    )


def visible_relationships(user_id):
    return (
        _own_relationships(user_id)
        .filter(
            Q(first_user_id=user_id, first_blocked=True)
            | Q(second_user_id=user_id, second_blocked=True)
            | Q(
                first_blocked=False,
                second_blocked=False,
                status__in=[Status.PENDING, Status.ACCEPTED],
            )
        )
        .order_by("-updated_at", "id")
    )


def request_friendship(caller, peer_id):
    """Return the relationship and whether this call created a new request."""
    pair = _pair(caller.user_id, peer_id)
    ensure_peer(caller, peer_id)
    with transaction.atomic():
        record, _ = Relationship.objects.select_for_update().get_or_create(**pair)
        if record.blocked:
            raise PermissionDenied("A friend request cannot be sent to this user.")
        if record.status == Status.ACCEPTED:
            raise Conflict("You are already friends.")
        if record.status == Status.PENDING:
            if record.requester_user_id == caller.user_id:
                return record, False
            raise Conflict("This user has already sent you a friend request.")
        record.request_id = uuid4()
        record.requester_user_id = caller.user_id
        record.status = Status.PENDING
        record.save(
            update_fields=["request_id", "requester_user_id", "status", "updated_at"]
        )
        record_notification(
            recipient_user_id=peer_id,
            actor_user_id=caller.user_id,
            kind="FRIEND_REQUEST",
            subject_id=record.request_id,
            dedupe_key=f"friend-request:{record.request_id}",
            payload={"peer_user_id": str(caller.user_id)},
        )
    return record, True


def decide_friendship(user_id, relationship_id, accept):
    result = Status.ACCEPTED if accept else Status.DECLINED
    with transaction.atomic():
        record = (
            _own_relationships(user_id)
            .select_for_update()
            .filter(request_id=relationship_id)
            .first()
        )
        if (
            record is None
            or record.requester_user_id in (None, user_id)
            or record.blocked
        ):
            raise NotFound("Friend request not found.")
        if record.status != result:
            if record.status != Status.PENDING:
                raise Conflict("This friend request is no longer pending.")
            record.status = result
            record.save(update_fields=["status", "updated_at"])
            record_notification(
                recipient_user_id=record.requester_user_id,
                actor_user_id=user_id,
                kind="FRIEND_ACCEPTED" if accept else "FRIEND_DECLINED",
                subject_id=record.request_id,
                dedupe_key=f"friend-decision:{record.request_id}:{result}",
                payload={"peer_user_id": str(user_id)},
            )
    return record


def set_blocked(caller, peer_id, *, blocked):
    pair = _pair(caller.user_id, peer_id)
    if blocked:
        ensure_peer(caller, peer_id)
    with transaction.atomic():
        rows = Relationship.objects.select_for_update()
        if blocked:
            record, _ = rows.get_or_create(**pair)
        else:
            record = rows.filter(**pair).first()
        if record is not None:
            field = record.block_field(caller.user_id)
            setattr(record, field, blocked)
            fields = [field, "updated_at"]
            if blocked and record.status == Status.PENDING:
                record.status = Status.DECLINED
                fields.append("status")
            record.save(update_fields=fields)


def messaging_permission(user_id, peer_id):
    record = Relationship.objects.filter(**_pair(user_id, peer_id)).first()
    return {
        "are_friends": record is not None and record.status == Status.ACCEPTED,
        "blocked": record is not None and record.blocked,
    }
