"""Schémas de l'API de connexion."""

from ninja import Field, Schema


class LoginIn(Schema):
    username: str = Field(..., min_length=1, max_length=150)
    password: str = Field(..., min_length=1, max_length=4096)


class MeOut(Schema):
    authenticated: bool
    username: str
