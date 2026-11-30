"""
Routes /api/auth : qui suis-je, se connecter, se déconnecter.

`me` et `login` sont les seules routes ouvertes de l'API avec `/health` (`auth=None`) :
toutes les autres exigent une session (réglage global dans config/api.py).

Protection CSRF : `SessionAuth` de django-ninja vérifie le jeton sur les routes fermées.
`login` étant ouverte, elle le vérifie elle-même, sinon un autre site pourrait connecter le
navigateur à son insu. C'est `me`, appelée en premier par le front, qui pose le cookie.
"""

from django.contrib import auth
from django.http import HttpRequest
from django.middleware.csrf import get_token
from ninja import Router, Status
from ninja.utils import check_csrf

from streaks.schemas import Detail

from . import services
from .schemas import LoginIn, MeOut

router = Router()


def _me(request: HttpRequest) -> dict:
    user = request.user
    return {"authenticated": user.is_authenticated, "username": user.get_username()}


@router.get("/me", response=MeOut, auth=None, summary="État de la connexion")
def me(request: HttpRequest):
    get_token(request)
    if request.user.is_authenticated:
        services.keep_alive(request)
    return _me(request)


@router.post(
    "/login",
    response={200: MeOut, 400: Detail, 403: Detail, 429: Detail},
    auth=None,
    summary="Ouvre une session",
)
def login(request: HttpRequest, payload: LoginIn):
    if check_csrf(request):
        return Status(403, {"detail": "Page expirée : recharge l'app et réessaie."})
    try:
        services.login(request, payload.username, payload.password)
    except services.TooManyFailures as exc:
        return Status(429, {"detail": str(exc)})
    except services.LoginError as exc:
        return Status(400, {"detail": str(exc)})
    return _me(request)


@router.post("/logout", response={204: None}, summary="Ferme la session")
def logout(request: HttpRequest):
    auth.logout(request)
    return Status(204, None)
