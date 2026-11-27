"""
Modèles des contrats passés avec soi-même.

Un `Contract` est l'engagement lui-même : son titre, son type, son « pourquoi ». Ses
termes (objectif, niveaux de réalisation, dates) sont portés par une `Attempt` : une
tentative. Signer verrouille les termes de la tentative en cours ; au terme, un bilan
lui donne un résultat. Relancer après un échec ouvre la tentative suivante du même
contrat, ce qui garde l'historique des essais et de leurs bilans.

Quatre types :
- objectif : un livrable et une date butoir, avec trois niveaux de réalisation ;
- saisonnier : des engagements à tenir pendant une période ;
- habitude : comme le saisonnier, 90 jours au moins, au moins un streak rattaché ;
- atemporel : un grand chantier sans échéance, revu à date régulière.

Autour d'une tentative : les `Amendment` (avenants, seule façon de changer des termes
signés) et les `Milestone` (jalons, modifiables librement). Le `JournalEntry` est la
fiche de suivi du contrat : notes écrites à la main et traces automatiques.

Les streaks rattachés sont les engagements réguliers du contrat (`Streak.contract`).
"""

from django.db import models


class Kind(models.TextChoices):
    OBJECTIVE = "objective", "Contrat objectif"
    SEASONAL = "seasonal", "Contrat saisonnier"
    HABIT = "habit", "Contrat habitude"
    TIMELESS = "timeless", "Contrat atemporel"


class Result(models.TextChoices):
    """Résultat d'une tentative, posé par le bilan."""

    SUCCESS = "success", "Réussi"
    PARTIAL = "partial", "Partiel"
    FAILURE = "failure", "Échec"


class Contract(models.Model):
    kind = models.CharField(max_length=10, choices=Kind.choices)
    title = models.CharField(max_length=120)
    emoji = models.CharField(max_length=8, blank=True)
    why = models.TextField(
        blank=True, help_text="Pourquoi je veux le réaliser : raisons profondes et concrètes."
    )
    means = models.TextField(blank=True, help_text="Moyens, connaissances et temps disponibles.")
    parent = models.ForeignKey(
        "self",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="follow_ups",
        help_text="Contrat dont celui-ci est le prolongement.",
    )
    next_review = models.DateField(
        null=True, blank=True, help_text="Prochaine revue (contrats atemporels)."
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    archive_note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return self.title

    @property
    def archived(self) -> bool:
        return self.archived_at is not None


class Attempt(models.Model):
    """Une tentative : les termes du contrat pour une période, sa signature et son bilan."""

    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, related_name="attempts")
    number = models.PositiveSmallIntegerField(help_text="1 pour la première tentative.")
    objective = models.TextField(blank=True, help_text="Ce à quoi je m'engage.")
    level_base = models.TextField(
        blank=True, help_text="Niveau de base : forcément réalisable avec les moyens actuels."
    )
    level_ambitious = models.TextField(blank=True, help_text="Niveau ambitieux.")
    level_eldorado = models.TextField(blank=True, help_text="L'El Dorado.")
    reward = models.CharField(max_length=200, blank=True, help_text="Récompense de fin de contrat.")
    start_date = models.DateField(null=True, blank=True)
    end_date = models.DateField(
        null=True, blank=True, help_text="Date butoir ou fin de période. Vide pour un atemporel."
    )
    signed_at = models.DateTimeField(null=True, blank=True)
    signature = models.CharField(max_length=100, blank=True)
    result = models.CharField(max_length=10, choices=Result.choices, blank=True)
    assessment = models.TextField(blank=True, help_text="Le bilan écrit au terme.")
    assessed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["contract", "number"], name="uniq_attempt_number"),
        ]

    def __str__(self) -> str:
        return f"{self.contract} — tentative {self.number}"

    @property
    def signed(self) -> bool:
        return self.signed_at is not None


class Amendment(models.Model):
    """Avenant : modification datée et motivée des termes d'une tentative signée."""

    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="amendments")
    reason = models.TextField()
    changes = models.JSONField(
        default=list, help_text="Liste de {field, label, before, after} : ce qui a changé."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self) -> str:
        return f"Avenant du {self.created_at:%d/%m/%Y} — {self.attempt}"


class Milestone(models.Model):
    """Jalon : étape clé d'une tentative. Se modifie librement, chaque changement est tracé."""

    attempt = models.ForeignKey(Attempt, on_delete=models.CASCADE, related_name="milestones")
    title = models.CharField(max_length=200)
    due_date = models.DateField(null=True, blank=True)
    done_on = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = [models.F("due_date").asc(nulls_last=True), "id"]

    def __str__(self) -> str:
        return self.title


class JournalEntry(models.Model):
    """Ligne de la fiche de suivi : note manuelle ou trace automatique d'un événement."""

    contract = models.ForeignKey(Contract, on_delete=models.CASCADE, related_name="journal")
    date = models.DateField()
    text = models.TextField()
    automatic = models.BooleanField(
        default=False, help_text="Trace écrite par l'app (signature, avenant, jalon, bilan…)."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date", "-created_at"]

    def __str__(self) -> str:
        return f"{self.date:%d/%m/%Y} — {self.text[:60]}"
