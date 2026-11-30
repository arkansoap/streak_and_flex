"""
Connexion à l'app. Le compte lui-même est un utilisateur Django (`auth.User`), créé par
`createsuperuser` ; ici ne vit que la mémoire des essais ratés.

Elle est en base et non en mémoire : gunicorn tourne à plusieurs processus, un compteur par
processus multiplierait le nombre d'essais permis et s'effacerait à chaque redémarrage.
"""

from django.db import models


class LoginFailure(models.Model):
    ip = models.CharField(max_length=45, help_text="Adresse d'où vient l'essai (IPv4 ou IPv6).")
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "essai de connexion raté"
        verbose_name_plural = "essais de connexion ratés"

    def __str__(self) -> str:
        return f"{self.ip} — {self.created_at:%d/%m/%Y %H:%M}"
