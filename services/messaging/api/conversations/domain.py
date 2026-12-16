from rest_framework.exceptions import ValidationError

MESSAGE_MAX_LENGTH = 6000


def normalize_body(body):
    """Adapt GO AVI's text-message rules for the Django API."""
    if not isinstance(body, str):
        raise ValidationError({"body": "Message body must be text."})
    stripped = body.strip()
    if not stripped:
        raise ValidationError({"body": "Message body cannot be empty."})
    if "\x00" in stripped:
        raise ValidationError({"body": "Message body cannot contain a null character."})
    if len(stripped) > MESSAGE_MAX_LENGTH:
        raise ValidationError(
            {"body": f"Message must be at most {MESSAGE_MAX_LENGTH} characters."}
        )
    return stripped
