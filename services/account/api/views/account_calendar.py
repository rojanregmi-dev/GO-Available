from django.utils.dateparse import parse_datetime
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.response import Response

from api.models import CalendarEntry
from api.serializers import CalendarEntrySerializer
from api.throttles import AccountUpdateThrottle
from api.views.account_session import current_account


def _range(request):
    start = parse_datetime(request.query_params.get("from", "") or "")
    end = parse_datetime(request.query_params.get("to", "") or "")
    return start, end


@extend_schema(
    methods=["GET"],
    auth=[{"bearerAuth": []}],
    responses={200: CalendarEntrySerializer(many=True)},
)
@extend_schema(
    methods=["POST"],
    auth=[{"bearerAuth": []}],
    request=CalendarEntrySerializer,
    responses={
        201: CalendarEntrySerializer,
        400: OpenApiResponse(description="Invalid calendar entry."),
    },
)
@api_view(["GET", "POST"])
@throttle_classes([AccountUpdateThrottle])
def calendar(request):
    account, error = current_account(request)
    if error:
        return error

    if request.method == "GET":
        entries = account.calendar_entries.all()
        start, end = _range(request)
        if start:
            entries = entries.filter(starts_at__gte=start)
        if end:
            entries = entries.filter(starts_at__lt=end)
        return Response(CalendarEntrySerializer(entries, many=True).data)

    serializer = CalendarEntrySerializer(data=request.data)
    serializer.is_valid(raise_exception=True)
    entry = serializer.save(account=account)
    return Response(CalendarEntrySerializer(entry).data, status=201)


@extend_schema(
    methods=["PATCH"],
    auth=[{"bearerAuth": []}],
    request=CalendarEntrySerializer,
    responses={200: CalendarEntrySerializer},
)
@extend_schema(
    methods=["DELETE"],
    auth=[{"bearerAuth": []}],
    responses={204: OpenApiResponse(description="Calendar entry deleted.")},
)
@api_view(["PATCH", "DELETE"])
@throttle_classes([AccountUpdateThrottle])
def calendar_entry(request, entry_id):
    account, error = current_account(request)
    if error:
        return error

    entry = CalendarEntry.objects.filter(account=account, id=entry_id).first()
    if entry is None:
        return Response({"detail": "Calendar entry not found."}, status=404)

    if request.method == "DELETE":
        entry.delete()
        return Response(status=204)

    serializer = CalendarEntrySerializer(entry, data=request.data, partial=True)
    serializer.is_valid(raise_exception=True)
    serializer.save()
    return Response(serializer.data)
