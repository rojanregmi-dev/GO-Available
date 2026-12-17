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
