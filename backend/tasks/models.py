"""
Modèle de la todo : ce qu'il ne faut pas oublier.

Une `Task` est une chose à faire une fois, à la différence du streak (un rendez-vous
régulier) et du jalon (une étape clé d'un contrat). Elle peut être rattachée à un
contrat, porter une date, et être envoyée dans Google Tasks.

Importance et urgence servent à la matrice d'Eisenhower. L'importance se choisit ;
l'urgence se déduit de la date (voir `services.is_urgent`), `urgent_flag` permet de la
forcer pour une tâche sans date.

Supprimer une tâche déjà envoyée chez Google ne l'efface pas tout de suite : elle est
marquée `deleted_at`, la synchronisation suivante la retire de Google puis de la base.
"""

from django.db import models


class Task(models.Model):
    title = models.CharField(max_length=200)
    notes = models.TextField(blank=True)
    contract = models.ForeignKey(
        "contracts.Contract",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="tasks",
        help_text="Contrat que cette tâche fait avancer. Vide : tâche libre.",
    )
    important = models.BooleanField(default=False)
    urgent_flag = models.BooleanField(
        default=False, help_text="Urgence forcée à la main, pour une tâche sans date proche."
    )
    due_date = models.DateField(null=True, blank=True, help_text="Jour où la tâche est à faire.")
    done_at = models.DateTimeField(null=True, blank=True)
    send_to_google = models.BooleanField(
        default=False, help_text="À envoyer dans Google Tasks à la prochaine synchronisation."
    )
    google_task_id = models.CharField(max_length=200, blank=True)
    google_synced_at = models.DateTimeField(null=True, blank=True)
    deleted_at = models.DateTimeField(
        null=True, blank=True, help_text="Supprimée, en attente de retrait côté Google."
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = [models.F("due_date").asc(nulls_last=True), "created_at"]

    def __str__(self) -> str:
        return self.title

    @property
    def done(self) -> bool:
        return self.done_at is not None

    @property
    def needs_sync(self) -> bool:
        """Vrai si Google n'a pas (ou plus) la dernière version de cette tâche."""
        wanted = self.send_to_google and self.deleted_at is None
        if not wanted:
            return bool(self.google_task_id)
        return not self.google_task_id or (
            self.google_synced_at is not None and self.updated_at > self.google_synced_at
        )
