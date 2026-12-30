import mimetypes

from django.http import FileResponse, Http404
from drf_spectacular.utils import OpenApiResponse, extend_schema
from PIL import Image, UnidentifiedImageError
from rest_framework.decorators import api_view, parser_classes, throttle_classes
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response

from api.models import Account
from api.serializers import AccountSerializer
from api.throttles import AccountUpdateThrottle
from api.views.account_session import current_account

ALLOWED_TYPES = {"image/jpeg", "image/png", "image/webp"}
MAX_AVATAR_BYTES = 2 * 1024 * 1024


@extend_schema(
    auth=[{"bearerAuth": []}],
    request={
        "multipart/form-data": {
            "type": "object",
            "properties": {"avatar": {"type": "string", "format": "binary"}},
            "required": ["avatar"],
        }
    },
    responses={
        200: AccountSerializer,
        400: OpenApiResponse(description="Invalid profile picture."),
        401: OpenApiResponse(description="Authentication required."),
        404: OpenApiResponse(description="Account not found."),
    },
)
@api_view(["POST"])
@parser_classes([MultiPartParser, FormParser])
@throttle_classes([AccountUpdateThrottle])
def upload_avatar(request):
    account, error = current_account(request)
    if error:
        return error

    uploaded = request.FILES.get("avatar")
    if uploaded is None:
        return Response({"detail": "Choose a profile picture to upload."}, status=400)
    if uploaded.size > MAX_AVATAR_BYTES:
        return Response(
            {"detail": "Profile picture must be 2 MB or smaller."}, status=400
        )
    if uploaded.content_type not in ALLOWED_TYPES:
        return Response(
            {"detail": "Use a JPEG, PNG, or WebP profile picture."}, status=400
        )
    try:
        Image.open(uploaded).verify()
    except (UnidentifiedImageError, OSError, ValueError):
        return Response(
            {"detail": "Use a JPEG, PNG, or WebP profile picture."}, status=400
        )
    uploaded.seek(0)

    if account.avatar:
        account.avatar.delete(save=False)
    account.avatar = uploaded
    account.save(update_fields=["avatar", "updated_at"])
    return Response(AccountSerializer(account).data)


@extend_schema(
    auth=[],
    responses={
        200: OpenApiResponse(description="Profile picture image."),
        404: OpenApiResponse(description="Profile picture not found."),
    },
)
@api_view(["GET"])
def avatar_image(request, user_id):
    account = Account.objects.filter(user_id=user_id).first()
    if account is None or not account.avatar:
        raise Http404("Profile picture not found.")
    content_type = (
        mimetypes.guess_type(account.avatar.name)[0] or "application/octet-stream"
    )
    return FileResponse(account.avatar.open("rb"), content_type=content_type)
