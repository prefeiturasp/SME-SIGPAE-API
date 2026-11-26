"""
ASGI config for SME-SIGPAE-API project.

It exposes the ASGI callable as a module-level variable named ``application``.
For more information on this file, see
https://docs.djangoproject.com/en/4.0/howto/deployment/asgi/
"""

import os

import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.production")
django.setup()

from channels.auth import AuthMiddlewareStack  # noqa
from channels.routing import ProtocolTypeRouter, URLRouter  # noqa
from django.core.asgi import get_asgi_application  # noqa

from src.dados_comuns.urls import ws_urlpatterns  # noqa

# SME-Sidecar-SDK temporariamente desativado (repositório privado).
# from sme_sidecar_sdk.integrations.asgi import instrument_asgi_application  # noqa


# Fetch Django ASGI application early to ensure AppRegistry is populated
# before importing consumers and AuthMiddlewareStack that may import ORM
# models.

django_asgi_app = get_asgi_application()

application = ProtocolTypeRouter(
    {
        "http": django_asgi_app,
        "websocket": AuthMiddlewareStack(URLRouter([*ws_urlpatterns])),
    }
)

# SME-Sidecar-SDK temporariamente desativado (repositório privado).
# application = instrument_asgi_application(application)
