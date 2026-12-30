from rest_framework.response import Response

from api.auth import AuthenticationError, get_current_user_from_headers
from api.models import Account


def current_account(request):
    try:
        current_user = get_current_user_from_headers(request.headers)
    except AuthenticationError:
        return None, Response({"detail": "Authentication required."}, status=401)

    account = Account.objects.filter(
        supabase_user_id=current_user.supabase_user_id
    ).first()
    if account is None:
        return None, Response({"detail": "Account not found."}, status=404)
    return account, None
