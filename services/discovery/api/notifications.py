"""Turn party changes into Social notifications without blocking the write."""

from goa_runtime.notifications import emit_notification

from api.models import JoinRequest


def _details(listing):
    return {
        "title": listing.title,
        "place": listing.place,
        "listing_id": str(listing.id),
    }


def notify_join(listing, item):
    details = _details(listing)
    if item.status == JoinRequest.Status.WAITLISTED:
        emit_notification(
            recipient_user_id=listing.user_id,
            actor_user_id=item.user_id,
            kind="JOIN_WAITLIST",
            subject_id=listing.id,
            dedupe_key=f"join-waitlist:{item.id}",
            payload=details,
        )
        emit_notification(
            recipient_user_id=item.user_id,
            actor_user_id=listing.user_id,
            kind="JOIN_WAITLISTED",
            subject_id=listing.id,
            dedupe_key=f"join-waitlisted:{item.id}",
            payload=details,
        )
        return
    emit_notification(
        recipient_user_id=listing.user_id,
        actor_user_id=item.user_id,
        kind="JOIN_REQUEST",
        subject_id=listing.id,
        dedupe_key=f"join-request:{item.id}",
        payload=details,
    )


def notify_decision(listing, item):
    kind = (
        "JOIN_APPROVED"
        if item.status == JoinRequest.Status.ACCEPTED
        else "JOIN_DECLINED"
    )
    emit_notification(
        recipient_user_id=item.user_id,
        actor_user_id=listing.user_id,
        kind=kind,
        subject_id=listing.id,
        dedupe_key=f"join-decision:{item.id}:{item.status}",
        payload=_details(listing),
    )


def notify_waitlisted(listing, guests):
    details = _details(listing)
    for user_id, request_id in guests:
        emit_notification(
            recipient_user_id=user_id,
            actor_user_id=listing.user_id,
            kind="JOIN_WAITLISTED",
            subject_id=listing.id,
            dedupe_key=f"join-waitlisted:{request_id}",
            payload=details,
        )


def notify_leave(listing, guest_id):
    emit_notification(
        recipient_user_id=listing.user_id,
        actor_user_id=guest_id,
        kind="PARTY_LEFT",
        subject_id=listing.id,
        dedupe_key=f"party-left:{listing.id}:{guest_id}",
        payload=_details(listing),
    )


def notify_closed(listing):
    details = _details(listing)
    guests = listing.join_requests.exclude(user_id=listing.user_id).values_list(
        "user_id", flat=True
    )
    for user_id in guests:
        emit_notification(
            recipient_user_id=user_id,
            actor_user_id=listing.user_id,
            kind="PARTY_CLOSED",
            subject_id=listing.id,
            dedupe_key=f"party-closed:{listing.id}:{user_id}",
            payload=details,
        )
