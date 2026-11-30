"""
Tests de la connexion, avec le vrai client Django : sessions, cookies et jeton CSRF réels
(le client de test de django-ninja les simule, il ne prouverait rien ici).
"""

from datetime import timedelta

import pytest
from django.contrib.auth.models import User
from django.contrib.sessions.models import Session
from django.test import Client, RequestFactory
from django.utils import timezone

from accounts import services
from accounts.models import LoginFailure
from config.api import api

PASSWORD = "un-mot-de-passe-de-test"
OPEN_ROUTES = {("GET", "/api/health"), ("GET", "/api/auth/me"), ("POST", "/api/auth/login")}


@pytest.fixture
def user(db):
    return User.objects.create_user("thibault", password=PASSWORD)


@pytest.fixture
def browser(user):
    """Un navigateur qui vérifie le CSRF et a déjà appelé `/auth/me`, comme le front."""
    client = Client(enforce_csrf_checks=True)
    client.get("/api/auth/me")
    return client


def post(client, path, payload=None, ip="203.0.113.7", csrf=True):
    headers = {"X-Forwarded-For": f"{ip}, 172.18.0.1"}
    if csrf:
        headers["X-CSRFToken"] = client.cookies["csrftoken"].value
    return client.post(path, payload or {}, content_type="application/json", headers=headers)


def login(client, password=PASSWORD, **kwargs):
    return post(client, "/api/auth/login", {"username": "thibault", "password": password}, **kwargs)


def test_every_route_is_closed_except_the_open_ones(db):
    """Parcourt le schéma : une route ajoutée plus tard sans protection ferait échouer ce test."""
    client = Client()
    checked = 0
    for path, methods in api.get_openapi_schema()["paths"].items():
        url = path.replace("{day}", "2026-01-01")
        while "{" in url:
            url = url[: url.index("{")] + "1" + url[url.index("}") + 1 :]
        for method in methods:
            if (method.upper(), path) in OPEN_ROUTES:
                continue
            response = client.generic(method.upper(), url, "{}", content_type="application/json")
            assert response.status_code == 401, f"{method} {path} → {response.status_code}"
            checked += 1
    assert checked > 25
    assert client.get("/api/google/callback?code=x&state=y").status_code == 401


def test_docs_are_not_public(db):
    client = Client()
    for path in ("/api/docs", "/api/openapi.json"):
        response = client.get(path)
        assert response.status_code == 302
        assert "/admin/login" in response["Location"]


def test_login_then_use_the_api_then_logout(browser):
    assert browser.get("/api/auth/me").json() == {"authenticated": False, "username": ""}
    response = login(browser)
    assert response.status_code == 200, response.content
    assert response.json() == {"authenticated": True, "username": "thibault"}
    assert browser.get("/api/streaks").status_code == 200

    assert post(browser, "/api/auth/logout").status_code == 204
    assert browser.get("/api/streaks").status_code == 401
    assert Session.objects.count() == 0


def test_wrong_password_and_unknown_user_answer_the_same(browser):
    wrong = login(browser, password="faux")
    unknown = post(browser, "/api/auth/login", {"username": "personne", "password": "faux"})
    assert wrong.status_code == unknown.status_code == 400
    assert wrong.json() == unknown.json()


def test_inactive_user_cannot_log_in(browser, user):
    user.is_active = False
    user.save()
    assert login(browser).status_code == 400


def test_csrf_is_required_to_log_in_and_to_write(browser):
    assert login(browser, csrf=False).status_code == 403
    login(browser)
    payload = {"title": "Tâche"}
    assert post(browser, "/api/tasks", payload, csrf=False).status_code == 403
    assert post(browser, "/api/tasks", payload).status_code == 201


def test_too_many_failures_block_the_address_only(browser):
    for _ in range(services.MAX_FAILURES):
        assert login(browser, password="faux").status_code == 400
    blocked = login(browser)
    assert blocked.status_code == 429
    assert "quart d'heure" in blocked.json()["detail"]
    assert login(browser, ip="198.51.100.4").status_code == 200


def test_block_ends_after_the_window(browser):
    for _ in range(services.MAX_FAILURES):
        login(browser, password="faux")
    old = timezone.now() - services.WINDOW - timedelta(seconds=1)
    LoginFailure.objects.update(created_at=old)
    assert login(browser).status_code == 200
    assert not LoginFailure.objects.exists()


def test_success_clears_failures(browser):
    login(browser, password="faux")
    login(browser)
    assert not LoginFailure.objects.exists()


@pytest.mark.parametrize(
    ("forwarded", "expected"),
    [
        ("203.0.113.7, 172.18.0.1", "203.0.113.7"),
        ("1.1.1.1, 203.0.113.7, 172.18.0.1", "203.0.113.7"),
        ("203.0.113.7", "203.0.113.7"),
        ("", "127.0.0.1"),
    ],
)
def test_client_ip_ignores_what_the_visitor_claims(forwarded, expected):
    headers = {"X-Forwarded-For": forwarded} if forwarded else {}
    assert services.client_ip(RequestFactory().get("/", headers=headers)) == expected


def test_opening_the_app_extends_the_session(browser):
    login(browser)
    Session.objects.update(expire_date=timezone.now() + timedelta(days=1))
    response = browser.get("/api/auth/me")
    assert Session.objects.get().expire_date > timezone.now() + timedelta(days=179)
    assert response.cookies["sessionid"]["max-age"] == 180 * 24 * 3600
    assert response.cookies["sessionid"]["samesite"] == "Lax"
    assert response.cookies["sessionid"]["httponly"]


def test_changing_the_password_closes_every_session(browser, user):
    login(browser)
    user.set_password("un-autre-mot-de-passe")
    user.save()
    assert browser.get("/api/streaks").status_code == 401
