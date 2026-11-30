"""
Règles de connexion : qui a le droit d'essayer, et ce qui se passe quand l'essai échoue.

Le mot de passe de l'app est la seule barrière devant les données : au bout de
`MAX_FAILURES` essais ratés depuis une même adresse, celle-ci attend `WINDOW` avant de
pouvoir réessayer, même avec le bon mot de passe. Une session déjà ouverte n'est pas
touchée, et une autre adresse non plus : personne ne peut enfermer Thibault dehors.
"""

from datetime import timedelta

from django.contrib import auth
from django.http import HttpRequest
from django.utils import timezone

from .models import LoginFailure

MAX_FAILURES = 5
WINDOW = timedelta(minutes=15)


class LoginError(Exception):
    """Connexion refusée, avec un message affichable."""


class TooManyFailures(LoginError):
    """Trop d'essais ratés depuis cette adresse."""


def client_ip(request: HttpRequest) -> str:
    """
    Adresse du visiteur, lue dans `X-Forwarded-For`.

    En prod deux proxys se suivent (celui de la machine, puis le nginx du conteneur) et
    chacun ajoute à la fin l'adresse de qui l'appelle : le visiteur est l'avant-dernier
    élément. Tout ce qui précède vient du visiteur lui-même, donc n'est pas fiable : lire
    le premier élément permettrait de contourner la limite en inventant une adresse.
    """
    forwarded = [p.strip() for p in request.headers.get("X-Forwarded-For", "").split(",")]
    hops = [p for p in forwarded if p]
    if len(hops) >= 2:
        ip = hops[-2]
    elif hops:
        ip = hops[0]
    else:
        ip = request.META.get("REMOTE_ADDR", "")
    return ip[:45]


def login(request: HttpRequest, username: str, password: str):
    """Ouvre la session, ou lève `LoginError`. Un succès efface les essais ratés de l'adresse."""
    ip = client_ip(request)
    LoginFailure.objects.filter(created_at__lt=timezone.now() - WINDOW).delete()
    if LoginFailure.objects.filter(ip=ip).count() >= MAX_FAILURES:
        raise TooManyFailures("Trop d'essais ratés. Réessaie dans un quart d'heure.")

    user = auth.authenticate(request, username=username, password=password)
    if user is None:
        LoginFailure.objects.create(ip=ip)
        raise LoginError("Identifiant ou mot de passe incorrect.")

    LoginFailure.objects.filter(ip=ip).delete()
    auth.login(request, user)
    return user


def keep_alive(request: HttpRequest) -> None:
    """
    Repousse l'expiration de la session (`SESSION_COOKIE_AGE`).

    Appelé à chaque ouverture de l'app, par `/auth/me` : tant qu'on s'en sert, on reste
    connecté. Marquer la session modifiée suffit, Django réécrit la base et le cookie.
    """
    request.session.modified = True
