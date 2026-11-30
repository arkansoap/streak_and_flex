"""
Modèles de l'entraînement : un plan, ses semaines, leurs séances.

Le plan dit quoi faire et quand. Il n'engage pas (c'est le rôle du contrat auquel il peut
être rattaché) : il se modifie librement. Valider une séance coche le streak du plan ; la
règle est dans `services.py`, `DayMark` en garde la trace pour pouvoir annuler proprement.
"""

from django.db import models


class Sport(models.TextChoices):
    SWIM = "swim", "Natation"
    BIKE = "bike", "Vélo"
    RUN = "run", "Course à pied"
    STRENGTH = "strength", "Renfo"
    RECOVERY = "recovery", "Récupération"
    RACE = "race", "Course"


class RaceKind(models.TextChoices):
    """Type d'échéance. Les épreuves de triathlon comptent pour les trois sports."""

    RUN10 = "run10", "10 km"
    HALF = "half", "Semi-marathon"
    MARATHON = "marathon", "Marathon"
    TRAIL = "trail", "Trail"
    TRI_S = "tri_s", "Triathlon S"
    TRI_M = "tri_m", "Triathlon M"
    TRI_L = "tri_l", "Triathlon L"


TRIATHLONS = {RaceKind.TRI_S, RaceKind.TRI_M, RaceKind.TRI_L}


class Phase(models.TextChoices):
    BASE = "base", "Base"
    DEVELOP = "develop", "Développement"
    SPECIFIC = "specific", "Spécifique"
    TAPER = "taper", "Affûtage"
    RACE = "race", "Semaine de course"
    RECOVER = "recover", "Récupération"


class Role(models.TextChoices):
    """Place d'une séance dans la semaine : c'est ce que le constructeur cherche à caser."""

    RUN_LONG = "run_long", "Sortie longue"
    RUN_QUALITY = "run_quality", "Course : qualité"
    RUN_EASY = "run_easy", "Course : footing"
    BIKE_LONG = "bike_long", "Vélo long"
    BIKE_EASY = "bike_easy", "Vélo souple"
    SWIM = "swim", "Natation"
    STRENGTH = "strength", "Renfo"
    RECOVERY = "recovery", "Récupération"
    RACE = "race", "Course"


ROLE_SPORT = {
    Role.RUN_LONG: Sport.RUN,
    Role.RUN_QUALITY: Sport.RUN,
    Role.RUN_EASY: Sport.RUN,
    Role.BIKE_LONG: Sport.BIKE,
    Role.BIKE_EASY: Sport.BIKE,
    Role.SWIM: Sport.SWIM,
    Role.STRENGTH: Sport.STRENGTH,
    Role.RECOVERY: Sport.RECOVERY,
    Role.RACE: Sport.RACE,
}


class Result(models.TextChoices):
    """Issue d'une séance. Les trois premières valent les trois niveaux du streak."""

    TODO = "todo", "À faire"
    DONE = "done", "Faite comme prévu"
    ADAPTED = "adapted", "Version allégée"
    MINIMUM = "minimum", "Le minimum"
    SKIPPED = "skipped", "Sautée"


class Plan(models.Model):
    title = models.CharField(max_length=120)
    goal = models.CharField(max_length=200, blank=True, help_text="Ce que vise le plan.")
    race_kind = models.CharField(max_length=10, choices=RaceKind.choices, blank=True)
    race_date = models.DateField(null=True, blank=True, help_text="Course principale.")
    start_date = models.DateField(help_text="Lundi de la première semaine.")
    streak = models.ForeignKey(
        "streaks.Streak",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="+",
        help_text="Streak coché quand une séance est validée.",
    )
    contract = models.ForeignKey(
        "contracts.Contract", null=True, blank=True, on_delete=models.SET_NULL, related_name="plans"
    )
    brief = models.JSONField(
        default=dict, help_text="Réponses données à l'assistant, pour reconstruire plus tard."
    )
    archived_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(
                models.Value(1),
                condition=models.Q(archived_at__isnull=True),
                name="one_active_training_plan",
            )
        ]

    def __str__(self) -> str:
        return self.title


class Week(models.Model):
    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="weeks")
    number = models.PositiveSmallIntegerField()
    monday = models.DateField()
    phase = models.CharField(max_length=10, choices=Phase.choices)
    light = models.BooleanField(default=False, help_text="Semaine allégée.")
    focus = models.CharField(max_length=200, blank=True, help_text="Objectif de la semaine.")

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["plan", "number"], name="uniq_week_per_plan")
        ]

    def __str__(self) -> str:
        return f"{self.plan} — semaine {self.number}"


class Session(models.Model):
    week = models.ForeignKey(Week, on_delete=models.CASCADE, related_name="sessions")
    date = models.DateField()
    planned_date = models.DateField(help_text="Jour prévu par le plan, avant tout déplacement.")
    time = models.TimeField(null=True, blank=True, help_text="Heure, pour un créneau fixe.")
    sport = models.CharField(max_length=10, choices=Sport.choices)
    role = models.CharField(max_length=12, choices=Role.choices)
    title = models.CharField(max_length=120)
    content = models.TextField(blank=True)
    duration = models.PositiveSmallIntegerField(default=0, help_text="Minutes prévues.")
    hard = models.BooleanField(default=False, help_text="Séance dure : jamais deux d'affilée.")
    race_kind = models.CharField(max_length=10, choices=RaceKind.choices, blank=True)
    auto = models.BooleanField(
        default=False,
        help_text="Récupération posée par l'app sur un jour vide, retirée s'il se remplit.",
    )
    result = models.CharField(max_length=10, choices=Result.choices, default=Result.TODO)
    note = models.TextField(blank=True)
    result_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["date", "time", "id"]

    def __str__(self) -> str:
        return f"{self.date} — {self.title}"


class DayMark(models.Model):
    """
    Ce que l'entraînement a fait au check-in d'un jour.

    `base_level` est le niveau coché à la main avant lui, `written_level` celui qu'il a écrit.
    Si le check-in ne vaut plus `written_level`, c'est que Thibault l'a changé depuis : sa
    valeur devient la nouvelle base. Sans cette trace, annuler une séance effacerait une
    coche faite à la main.
    """

    streak = models.ForeignKey("streaks.Streak", on_delete=models.CASCADE, related_name="+")
    date = models.DateField()
    base_level = models.PositiveSmallIntegerField(null=True, blank=True)
    written_level = models.PositiveSmallIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["streak", "date"], name="uniq_training_daymark")
        ]

    def __str__(self) -> str:
        return f"{self.streak} — {self.date}"


class Template(models.Model):
    """Séance ajoutée à la banque par Thibault ; celles d'origine sont dans `library.py`."""

    role = models.CharField(max_length=12, choices=Role.choices)
    phases = models.JSONField(default=list, help_text="Phases où elle sert. Vide : toutes.")
    title = models.CharField(max_length=120)
    content = models.TextField(blank=True)
    duration = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Minutes, échauffement compris. Vide : selon la semaine."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["role", "created_at"]

    def __str__(self) -> str:
        return self.title
