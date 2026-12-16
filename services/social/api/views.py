from uuid import uuid4

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils.crypto import constant_time_compare
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import (
    APIException,
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.response import Response

from api.dependencies import DependencyUnavailable, _get_json, get_caller
from api.models import Relationship

Status = Relationship.Status


class Conflict(APIException):
    status_code = 409


class PeerRequest(serializers.Serializer):
    peer_user_id = serializers.UUIDField()


class DecisionRequest(serializers.Serializer):
    accept = serializers.BooleanField()


def _pair(user_id, peer_id):
    if user_id == peer_id:
        raise ValidationError({"peer_user_id": "Choose another GO A user."})
    first, second = sorted((user_id, peer_id))
    return {"first_user_id": first, "second_user_id": second}


def _own_relationships(user_id):
    return Relationship.objects.filter(
        Q(first_user_id=user_id) | Q(second_user_id=user_id)
    )


def _response(record, user_id):
    return {
        "id": str(record.request_id or record.pk),
        "peer_user_id": str(record.peer(user_id)),
        "status": record.status,
        "incoming": record.requester_user_id == record.peer(user_id),
        "blocked_by_you": getattr(record, record.block_field(user_id)),
    }


def _ensure_peer(caller, peer_id):
    _get_json(
        settings.ACCOUNT_SERVICE_URL,
        f"/api/v1/account/people?user_id={peer_id}",
        caller.authorization,
        "Account",
    )


@api_view(["GET", "POST"])
def relationships(request):
    caller = get_caller(request)
    if request.method == "GET":
        visible = _own_relationships(caller.user_id).filter(
            Q(first_user_id=caller.user_id, first_blocked=True)
            | Q(second_user_id=caller.user_id, second_blocked=True)
            | Q(
                first_blocked=False,
                second_blocked=False,
                status__in=[Status.PENDING, Status.ACCEPTED],
            )
        )
        return Response(
            [
                _response(row, caller.user_id)
                for row in visible.order_by("-updated_at", "id")
            ]
        )

    payload = PeerRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    peer_id = payload.validated_data["peer_user_id"]
    pair = _pair(caller.user_id, peer_id)
    _ensure_peer(caller, peer_id)
    with transaction.atomic():
        record, _ = Relationship.objects.select_for_update().get_or_create(**pair)
        if record.blocked:
            raise PermissionDenied("A friend request cannot be sent to this user.")
        if record.status == Status.ACCEPTED:
            raise Conflict("You are already friends.")
        if record.status == Status.PENDING:
            if record.requester_user_id == caller.user_id:
                return Response(_response(record, caller.user_id))
            raise Conflict("This user has already sent you a friend request.")
        record.request_id = uuid4()
        record.requester_user_id = caller.user_id
        record.status = Status.PENDING
        record.save(
            update_fields=["request_id", "requester_user_id", "status", "updated_at"]
        )
    return Response(_response(record, caller.user_id), status=201)


@api_view(["POST"])
def decide(request, relationship_id):
    caller = get_caller(request)
    payload = DecisionRequest(data=request.data)
    payload.is_valid(raise_exception=True)
    result = Status.ACCEPTED if payload.validated_data["accept"] else Status.DECLINED
    with transaction.atomic():
        record = (
            _own_relationships(caller.user_id)
            .select_for_update()
            .filter(request_id=relationship_id)
            .first()
        )
        if (
            record is None
            or record.requester_user_id in (None, caller.user_id)
            or record.blocked
        ):
            raise NotFound("Friend request not found.")
        if record.status != result:
            if record.status != Status.PENDING:
                raise Conflict("This friend request is no longer pending.")
            record.status = result
            record.save(update_fields=["status", "updated_at"])
    return Response(_response(record, caller.user_id))


@api_view(["PUT", "DELETE"])
def block(request, peer_id):
    caller = get_caller(request)
    pair = _pair(caller.user_id, peer_id)
    if request.method == "PUT":
        _ensure_peer(caller, peer_id)
    with transaction.atomic():
        rows = Relationship.objects.select_for_update()
        if request.method == "PUT":
            record, _ = rows.get_or_create(**pair)
        else:
            record = rows.filter(**pair).first()
        if record is not None:
            field = record.block_field(caller.user_id)
            setattr(record, field, request.method == "PUT")
            fields = [field, "updated_at"]
            if request.method == "PUT" and record.status == Status.PENDING:
                record.status = Status.DECLINED
                fields.append("status")
            record.save(update_fields=fields)
    return Response(status=204)


@api_view(["GET"])
def messaging_permission(request, peer_id):
    key = settings.SOCIAL_MESSAGING_KEY
    if not key:
        raise DependencyUnavailable("Messaging integration is unavailable.")
    if not constant_time_compare(key, request.headers.get("X-Messaging-Key", "")):
        raise PermissionDenied("Messaging service credentials are required.")
    caller = get_caller(request)
    record = Relationship.objects.filter(**_pair(caller.user_id, peer_id)).first()
    return Response(
        {
            "are_friends": record is not None and record.status == Status.ACCEPTED,
            "blocked": record is not None and record.blocked,
        }
    )
