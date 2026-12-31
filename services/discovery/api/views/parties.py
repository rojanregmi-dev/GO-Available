from django.db import transaction
from django.db.models import Exists, OuterRef, Prefetch, Q, Subquery
from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.exceptions import (
    APIException,
    AuthenticationFailed,
    NotFound,
    PermissionDenied,
)
from rest_framework.response import Response

from api.auth import AuthenticationError, get_current_user_from_headers
from api.clock import now
from api.models import Admission, JoinRequest, Listing
from api.notifications import (
    notify_decision,
    notify_join,
    notify_leave,
    notify_waitlisted,
)
from api.party_events import notify_party
from api.party_identity import get_caller
from api.throttles import ListingWriteThrottle

Status = JoinRequest.Status
BEARER = [{"bearerAuth": []}]


class Conflict(APIException):
    status_code = 409


class JoinResponse(serializers.ModelSerializer):
    class Meta:
        model = JoinRequest
        fields = ["id", "user_id", "status"]


class Decision(serializers.Serializer):
    accept = serializers.BooleanField()


class PartyResponse(serializers.Serializer):
    id = serializers.UUIDField()
    title = serializers.CharField()
    place = serializers.CharField()
    starts_at = serializers.DateTimeField()
    role = serializers.ChoiceField(choices=["HOST", *Status.values])
    spots_left = serializers.IntegerField()
    chat_open = serializers.BooleanField()
    latest_join = serializers.UUIDField(allow_null=True)
    request_id = serializers.UUIDField(allow_null=True)
    active = serializers.BooleanField()


class AdmissionResponse(serializers.ModelSerializer):
    class Meta:
        model = Admission
        fields = ["id", "user_id", "created_at"]


class PartyAccessResponse(PartyResponse):
    admissions = AdmissionResponse(many=True)
    member_ids = serializers.ListField(child=serializers.UUIDField())


def _identity(request):
    caller = get_caller(request)
    try:
        signed_in = get_current_user_from_headers(request.headers)
    except AuthenticationError as exc:
        raise AuthenticationFailed("Invalid bearer token.") from exc
    return caller.user_id, signed_in.supabase_user_id


def _activities():
    return Listing.objects.filter(mode=Listing.Mode.ACTIVITY)


def _host(listing, identity):
    return (listing.user_id, listing.supabase_user_id) == identity


def _party(listing, role, member_ids=None):
    result = {
        "id": listing.id,
        "title": listing.title,
        "place": listing.place,
        "starts_at": listing.starts_at,
        "role": role,
        "spots_left": listing.capacity - listing.filled_count,
        "active": listing.closed_at is None and listing.ends_at > now(),
        "request_id": (
            listing.my_requests[0].pk if getattr(listing, "my_requests", None) else None
        ),
        "latest_join": (
            getattr(listing, "latest_join", None)
            if role in ("HOST", Status.ACCEPTED)
            else None
        ),
        "chat_open": role in ("HOST", Status.ACCEPTED)
        and (
            len(member_ids) > 1 or listing.admissions.exists()
            if member_ids is not None
            else listing.has_guests or listing.has_history
        ),
    }
    if member_ids is not None:
        result["member_ids"] = member_ids
    return result


def _listing(listing_id, lock=False):
    records = _activities()
    if lock:
        records = records.select_for_update()
    listing = records.filter(pk=listing_id).first()
    if listing is None:
        raise NotFound("Party not found.")
    return listing


def _check_open(listing, *, require_space=True):
    if listing.closed_at is not None or listing.ends_at <= now():
        raise Conflict("This party is closed.")
    if require_space and listing.filled_count >= listing.capacity:
        raise Conflict("This party is full.")


@extend_schema(auth=BEARER, responses=PartyResponse(many=True))
@api_view(["GET"])
def parties(request):
    identity = _identity(request)
    own_requests = JoinRequest.objects.filter(user_id=identity[0])
    rows = (
        _activities()
        .filter(
            Q(user_id=identity[0], supabase_user_id=identity[1])
            | Q(join_requests__user_id=identity[0])
        )
        .annotate(
            has_history=Exists(Admission.objects.filter(listing_id=OuterRef("pk"))),
            has_guests=Exists(
                JoinRequest.objects.filter(
                    listing_id=OuterRef("pk"), status=Status.ACCEPTED
                )
            ),
            latest_join=Subquery(
                Admission.objects.filter(listing_id=OuterRef("pk"))
                .order_by("-created_at", "-id")
                .values("id")[:1]
            ),
        )
        .distinct()
        .prefetch_related(
            Prefetch("join_requests", queryset=own_requests, to_attr="my_requests")
        )
        .order_by("-starts_at", "id")
    )
    result = [
        _party(row, "HOST" if _host(row, identity) else row.my_requests[0].status)
        for row in rows
        if _host(row, identity) or row.my_requests
    ]
    return Response(PartyResponse(result, many=True).data)


@extend_schema(auth=BEARER, responses=PartyAccessResponse)
@api_view(["GET"])
def party_access(request, listing_id):
    identity = _identity(request)
    row = _listing(listing_id)
    accepted = list(
        row.join_requests.filter(status=Status.ACCEPTED).values_list(
            "user_id", flat=True
        )
    )
    is_host = _host(row, identity)
    if not is_host and identity[0] not in accepted:
        raise NotFound("Party chat not found.")
    result = _party(
        row, "HOST" if is_host else Status.ACCEPTED, [row.user_id, *accepted]
    )
    result["admissions"] = list(row.admissions.all())
    if result["admissions"]:
        result["latest_join"] = result["admissions"][-1].id
    return Response(PartyAccessResponse(result).data)


@extend_schema(methods=["GET"], auth=BEARER, responses=JoinResponse(many=True))
@extend_schema(
    methods=["POST"],
    auth=BEARER,
    request=None,
    responses={200: JoinResponse, 201: JoinResponse},
)
@api_view(["GET", "POST"])
@throttle_classes([ListingWriteThrottle])
def join_requests(request, listing_id):
    identity = _identity(request)
    if request.method == "GET":
        row = _listing(listing_id)
        if not _host(row, identity):
            raise NotFound("Party not found.")
        return Response(
            JoinResponse(row.join_requests.order_by("created_at", "id"), many=True).data
        )

    with transaction.atomic():
        row = _listing(listing_id, lock=True)
        if identity[0] == row.user_id or identity[1] == row.supabase_user_id:
            raise PermissionDenied("Hosts are already part of their party.")
        existing = row.join_requests.filter(user_id=identity[0]).first()
        if existing is not None:
            return Response(JoinResponse(existing).data)
        _check_open(row, require_space=False)
        status = (
            Status.WAITLISTED if row.filled_count >= row.capacity else Status.PENDING
        )
        item = row.join_requests.create(user_id=identity[0], status=status)
        notify_party(row)
        notify_join(row, item)
    return Response(JoinResponse(item).data, status=201)


@extend_schema(auth=BEARER, request=Decision, responses=JoinResponse)
@api_view(["POST"])
@throttle_classes([ListingWriteThrottle])
def decide_join_request(request, listing_id, request_id):
    identity = _identity(request)
    payload = Decision(data=request.data)
    payload.is_valid(raise_exception=True)
    result = Status.ACCEPTED if payload.validated_data["accept"] else Status.DECLINED
    with transaction.atomic():
        row = _listing(listing_id, lock=True)
        if not _host(row, identity):
            raise NotFound("Party not found.")
        item = row.join_requests.filter(pk=request_id).first()
        if item is None:
            raise NotFound("Join request not found.")
        if item.status == result:
            return Response(JoinResponse(item).data)
        if item.status not in (Status.PENDING, Status.WAITLISTED):
            raise Conflict("This request already has a decision.")
        if result == Status.ACCEPTED:
            _check_open(row)
            row.filled_count += 1
            row.save(update_fields=["filled_count", "updated_at"])
        item.status = result
        item.save(update_fields=["status"])
        if result == Status.ACCEPTED:
            Admission.objects.create(listing=row, user_id=item.user_id)
            if row.filled_count >= row.capacity:
                waiting = list(
                    row.join_requests.filter(status=Status.PENDING).values_list(
                        "user_id", "id"
                    )
                )
                row.join_requests.filter(status=Status.PENDING).update(
                    status=Status.WAITLISTED
                )
                notify_waitlisted(row, waiting)
        notify_party(row)
        notify_decision(row, item)
    return Response(JoinResponse(item).data)


@extend_schema(auth=BEARER, request=None, responses={204: None})
@api_view(["DELETE"])
@throttle_classes([ListingWriteThrottle])
def leave_party(request, listing_id, request_id):
    """Cancel only the caller's request. A stale retry cannot remove a new request."""
    user_id, _ = _identity(request)
    with transaction.atomic():
        row = _listing(listing_id, lock=True)
        item = row.join_requests.filter(pk=request_id, user_id=user_id).first()
        if item is None:
            return Response(status=204)
        if item.status == Status.DECLINED:
            raise Conflict("This request already has a decision.")
        if item.status == Status.ACCEPTED:
            row.filled_count -= 1
            row.save(update_fields=["filled_count", "updated_at"])
        item.delete()
        notify_party(row, user_id)
        notify_leave(row, user_id)
    return Response(status=204)
