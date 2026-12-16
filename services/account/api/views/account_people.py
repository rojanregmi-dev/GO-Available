from drf_spectacular.utils import extend_schema
from rest_framework import serializers
from rest_framework.decorators import api_view
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from api.auth import AuthenticationError, get_current_user_from_headers
from api.models import Account


class PublicPerson(serializers.ModelSerializer):
    class Meta:
        model = Account
        fields = ["user_id", "username", "display_name"]


class PeopleQuery(serializers.Serializer):
    username = serializers.CharField(required=False, max_length=30)
    user_id = serializers.ListField(
        child=serializers.UUIDField(), required=False, allow_empty=False, max_length=100
    )

    def validate(self, data):
        if len(data) != 1:
            raise ValidationError("Supply a username or one to 100 user IDs.")
        return data


@extend_schema(
    auth=[{"bearerAuth": []}],
    parameters=[PeopleQuery],
    responses=PublicPerson(many=True),
)
@api_view(["GET"])
def people(request):
    try:
        get_current_user_from_headers(request.headers)
    except AuthenticationError:
        return Response({"detail": "Authentication required."}, status=401)
    query = PeopleQuery(data=request.query_params)
    query.is_valid(raise_exception=True)
    data = query.validated_data
    if "username" in data:
        accounts = Account.objects.filter(
            username=data["username"].removeprefix("@").lower()
        )
    else:
        accounts = Account.objects.filter(user_id__in=data["user_id"])
    matches = list(accounts)
    if not matches:
        raise NotFound("GO account not found.")
    return Response(PublicPerson(matches, many=True).data)
