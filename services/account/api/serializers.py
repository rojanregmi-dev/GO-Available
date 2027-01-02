from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from api.models import Account, CalendarEntry


def avatar_path(account):
    if not account.avatar:
        return None
    return f"/api/v1/account/avatars/{account.user_id}"


class AccountSerializer(serializers.ModelSerializer):
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = Account
        fields = [
            "user_id",
            "user_number",
            "username",
            "display_name",
            "date_of_birth",
            "avatar_url",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    @extend_schema_field(serializers.CharField(allow_null=True))
    def get_avatar_url(self, account):
        return avatar_path(account)


class CalendarEntrySerializer(serializers.ModelSerializer):
    class Meta:
        model = CalendarEntry
        fields = [
            "id",
            "title",
            "kind",
            "starts_at",
            "ends_at",
            "place",
            "note",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, data):
        starts_at = data.get("starts_at", getattr(self.instance, "starts_at", None))
        ends_at = data.get("ends_at", getattr(self.instance, "ends_at", None))
        if starts_at and ends_at and ends_at < starts_at:
            raise serializers.ValidationError("End time must be after the start time.")
        title = data.get("title", getattr(self.instance, "title", ""))
        if isinstance(title, str):
            data["title"] = title.strip()
            if not data["title"] and "title" in data:
                raise serializers.ValidationError("Title is required.")
        return data
