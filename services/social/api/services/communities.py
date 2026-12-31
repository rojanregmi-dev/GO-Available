"""Named community groups. Social owns membership; Account confirms people exist."""

from django.db import transaction
from django.db.models import Count
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from api.dependencies import ensure_peer
from api.models import Community, CommunityMember
from api.services.notifications import record as record_notification
from api.services.relationships import messaging_permission

NAME_MIN = 3
NAME_MAX = 40
MEMBER_LIMIT = 50


def _name(value):
    name = " ".join(str(value or "").split())
    if len(name) < NAME_MIN or len(name) > NAME_MAX:
        raise ValidationError(
            {"name": f"Use a group name with {NAME_MIN} to {NAME_MAX} characters."}
        )
    return name


def _membership(user_id, community_id):
    member = (
        CommunityMember.objects.select_related("community")
        .filter(community_id=community_id, user_id=user_id)
        .first()
    )
    if member is None:
        raise NotFound("Group not found.")
    return member


def list_communities(user_id):
    ids = CommunityMember.objects.filter(user_id=user_id).values_list(
        "community_id", flat=True
    )
    return (
        Community.objects.filter(id__in=ids)
        .annotate(member_count=Count("members"))
        .order_by("-created_at", "id")
    )


def get_community(user_id, community_id):
    _membership(user_id, community_id)
    community = (
        Community.objects.filter(id=community_id)
        .annotate(member_count=Count("members"))
        .first()
    )
    if community is None:
        raise NotFound("Group not found.")
    community.member_rows = list(
        CommunityMember.objects.filter(community_id=community_id).order_by(
            "joined_at", "user_id"
        )
    )
    return community


def create_community(caller, name):
    community = Community.objects.create(name=_name(name), owner_user_id=caller.user_id)
    CommunityMember.objects.create(community=community, user_id=caller.user_id)
    return get_community(caller.user_id, community.id)


def add_member(caller, community_id, peer_id):
    if caller.user_id == peer_id:
        raise ValidationError({"peer_user_id": "Choose another GO A user."})
    ensure_peer(caller, peer_id)
    permission = messaging_permission(caller.user_id, peer_id)
    if permission["blocked"] or not permission["are_friends"]:
        raise PermissionDenied("Add a friend to this group.")
    with transaction.atomic():
        community = (
            Community.objects.select_for_update().filter(id=community_id).first()
        )
        if (
            community is None
            or not CommunityMember.objects.filter(
                community=community, user_id=caller.user_id
            ).exists()
        ):
            raise NotFound("Group not found.")
        if CommunityMember.objects.filter(community=community).count() >= MEMBER_LIMIT:
            raise ValidationError({"peer_user_id": "This group is full."})
        member, created = CommunityMember.objects.get_or_create(
            community=community, user_id=peer_id
        )
        if created:
            record_notification(
                recipient_user_id=peer_id,
                actor_user_id=caller.user_id,
                kind="COMMUNITY_ADDED",
                subject_id=community.id,
                dedupe_key=f"community-added:{community.id}:{peer_id}",
                payload={"title": community.name, "peer_user_id": str(caller.user_id)},
            )
    return get_community(caller.user_id, community_id), created


def community_access(user_id, community_id):
    community = get_community(user_id, community_id)
    return {
        "id": str(community.id),
        "name": community.name,
        "member_ids": [str(row.user_id) for row in community.member_rows],
    }


def leave_community(user_id, community_id):
    with transaction.atomic():
        community = (
            Community.objects.select_for_update().filter(id=community_id).first()
        )
        member = (
            CommunityMember.objects.select_for_update()
            .filter(community_id=community_id, user_id=user_id)
            .first()
        )
        if community is None or member is None:
            raise NotFound("Group not found.")
        member.delete()
        remaining = list(
            CommunityMember.objects.filter(community=community).order_by(
                "joined_at", "user_id"
            )
        )
        if not remaining:
            community.delete()
            return
        if community.owner_user_id == user_id:
            community.owner_user_id = remaining[0].user_id
            community.save(update_fields=["owner_user_id"])
