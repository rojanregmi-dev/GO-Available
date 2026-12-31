from rest_framework import serializers

from api.models import Relationship


class PeerRequest(serializers.Serializer):
    peer_user_id = serializers.UUIDField()


class DecisionRequest(serializers.Serializer):
    accept = serializers.BooleanField()


class RelationshipResponse(serializers.Serializer):
    id = serializers.UUIDField()
    peer_user_id = serializers.UUIDField()
    status = serializers.ChoiceField(choices=Relationship.Status.choices)
    incoming = serializers.BooleanField()
    blocked_by_you = serializers.BooleanField()

    def to_representation(self, record):
        user_id = self.context["user_id"]
        return {
            "id": str(record.request_id or record.pk),
            "peer_user_id": str(record.peer(user_id)),
            "status": record.status,
            "incoming": record.requester_user_id == record.peer(user_id),
            "blocked_by_you": getattr(record, record.block_field(user_id)),
        }


class PermissionResponse(serializers.Serializer):
    are_friends = serializers.BooleanField()
    blocked = serializers.BooleanField()


class NotificationResponse(serializers.Serializer):
    id = serializers.UUIDField()
    actor_user_id = serializers.UUIDField(allow_null=True)
    kind = serializers.CharField()
    subject_id = serializers.UUIDField(allow_null=True)
    payload = serializers.DictField()
    read_at = serializers.DateTimeField(allow_null=True)
    created_at = serializers.DateTimeField()

    def to_representation(self, record):
        return {
            "id": str(record.id),
            "actor_user_id": (
                str(record.actor_user_id) if record.actor_user_id else None
            ),
            "kind": record.kind,
            "subject_id": str(record.subject_id) if record.subject_id else None,
            "payload": record.payload,
            "read_at": record.read_at.isoformat() if record.read_at else None,
            "created_at": record.created_at.isoformat(),
        }


class NotificationInboxResponse(serializers.Serializer):
    unread = serializers.IntegerField()
    items = NotificationResponse(many=True)


class CommunityNameRequest(serializers.Serializer):
    name = serializers.CharField(max_length=40)


class CommunityMemberResponse(serializers.Serializer):
    user_id = serializers.UUIDField()
    joined_at = serializers.DateTimeField()


class CommunityResponse(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    owner_user_id = serializers.UUIDField()
    member_count = serializers.IntegerField()
    created_at = serializers.DateTimeField()
    members = CommunityMemberResponse(many=True, required=False)

    def to_representation(self, record):
        data = {
            "id": str(record.id),
            "name": record.name,
            "owner_user_id": str(record.owner_user_id),
            "member_count": getattr(record, "member_count", record.members.count()),
            "created_at": record.created_at.isoformat(),
        }
        rows = getattr(record, "member_rows", None)
        if rows is not None:
            data["members"] = [
                {"user_id": str(row.user_id), "joined_at": row.joined_at.isoformat()}
                for row in rows
            ]
        return data


class CommunityAccessResponse(serializers.Serializer):
    id = serializers.UUIDField()
    name = serializers.CharField()
    member_ids = serializers.ListField(child=serializers.UUIDField())


class NotificationIngestRequest(serializers.Serializer):
    recipient_user_id = serializers.UUIDField()
    actor_user_id = serializers.UUIDField(required=False, allow_null=True)
    kind = serializers.CharField(max_length=40)
    subject_id = serializers.UUIDField(required=False, allow_null=True)
    payload = serializers.DictField(required=False)
    dedupe_key = serializers.CharField(max_length=120)
