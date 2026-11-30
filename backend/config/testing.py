"""
Client de test déjà connecté.

Toute l'API exige une session (config/api.py). Les tests d'un domaine ne portent pas sur la
connexion : ils utilisent ce client, qui joint un utilisateur à chaque requête. Les règles
de connexion ont leurs propres tests, avec de vraies sessions (accounts/tests/).
"""

from django.contrib.auth.models import User
from ninja.testing import TestClient


class LoggedInClient(TestClient):
    def request(self, method, path, data=None, json=None, **request_params):
        request_params.setdefault("user", User(username="test"))
        return super().request(method, path, data, json, **request_params)
