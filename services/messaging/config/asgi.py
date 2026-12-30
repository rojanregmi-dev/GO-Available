import os

from channels.routing import ProtocolTypeRouter, URLRouter
from django.core.asgi import get_asgi_application
from django.urls import path

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
http = get_asgi_application()

from api.consumer import LiveInbox

application = ProtocolTypeRouter(
    {
        "http": http,
        "websocket": URLRouter([path("api/v1/messaging/live", LiveInbox.as_asgi())]),
    }
)
