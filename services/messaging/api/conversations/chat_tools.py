from datetime import timezone

from api.conversations.service import send_message
from api.models import Message


def create_plan(caller, conversation, *, client_message_id, title, planned_at, place):
    """Put a GO AVI style plan card in the same history as text messages."""
    payload = {
        "title": title,
        "planned_at": (
            planned_at.astimezone(timezone.utc).isoformat(timespec="microseconds")
            if planned_at is not None
            else None
        ),
        "place": place or None,
    }
    return send_message(
        caller,
        conversation,
        client_message_id=client_message_id,
        body=title,
        kind=Message.Kind.PLAN_CARD,
        payload=payload,
    )
