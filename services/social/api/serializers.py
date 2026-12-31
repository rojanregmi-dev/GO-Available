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


class NotificationIngestRequest(serializers.Serializer):
    recipient_user_id = serializers.UUIDField()
    actor_user_id = serializers.UUIDField(required=False, allow_null=True)
    kind = serializers.CharField(max_length=40)
    subject_id = serializers.UUIDField(required=False, allow_null=True)
    payload = serializers.DictField(required=False)
    dedupe_key = serializers.CharField(max_length=120)
