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
    LONG_ROAD = "long_road", "Ultra sur route"
    TRAIL = "trail", "Trail"
    ULTRA = "ultra", "Ultra-trail"
    TRI_XS = "tri_xs", "Triathlon XS"
    TRI_S = "tri_s", "Triathlon S"
    TRI_M = "tri_m", "Triathlon M"
    TRI_HALF = "tri_half", "Triathlon half"
    TRI_L = "tri_l", "Triathlon L"
    TRI_XL = "tri_xl", "Triathlon XL"
    TRI_XXL = "tri_xxl", "Triathlon XXL"
    SWIMRUN = "swimrun", "Swimrun"


LONG_TRIATHLONS = (RaceKind.TRI_HALF, RaceKind.TRI_L, RaceKind.TRI_XL, RaceKind.TRI_XXL)
TRIATHLONS = {RaceKind.TRI_XS, RaceKind.TRI_S, RaceKind.TRI_M, *LONG_TRIATHLONS}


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
    BIKE_QUALITY = "bike_quality", "Vélo : qualité"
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
    Role.BIKE_QUALITY: Sport.BIKE,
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
        default=dict, help_text="Réglages du plan : disponibilités, volume, envies."
    )
    continuous = models.BooleanField(
        default=False, help_text="Sans date de fin : l'app ajoute seule les semaines à venir."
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
    state = models.JSONField(
        default=dict, blank=True, help_text="État du constructeur après elle, pour continuer."
    )
    inputs = models.JSONField(
        default=dict, blank=True, help_text="Empreintes des réglages et dossards qui l'ont faite."
    )
    declined = models.CharField(
        max_length=64, blank=True, help_text="Empreinte de la proposition écartée."
    )

    class Meta:
        ordering = ["number"]
        constraints = [
            models.UniqueConstraint(fields=["plan", "number"], name="uniq_week_per_plan")
        ]

    def __str__(self) -> str:
        return f"{self.plan} — semaine {self.number}"


class SpecialWeek(models.Model):
    """
    Une semaine à part : des sports impossibles, ou moins de temps. Peut précéder la semaine en
    base, qui la suit alors à sa création. `removed` garde les séances enlevées et `before`
    l'en-tête, pour rendre la semaine d'origine ; `created` les séances posées à la place.
    """

    plan = models.ForeignKey(Plan, on_delete=models.CASCADE, related_name="specials")
    monday = models.DateField()
    out = models.JSONField(default=dict, help_text="Par sport, les jours où il est impossible.")
    minutes = models.JSONField(
        null=True, blank=True, help_text="Temps de chaque jour, s'il change."
    )
    removed = models.JSONField(default=list, blank=True)
    created = models.JSONField(default=list, blank=True)
    before = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["monday"]
        constraints = [
            models.UniqueConstraint(fields=["plan", "monday"], name="one_special_per_week")
        ]

    def __str__(self) -> str:
        return f"{self.plan} — semaine à part du {self.monday}"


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
    template_key = models.CharField(
        max_length=40, blank=True, help_text="Séance de la banque dont elle est une copie."
    )
    blocks = models.JSONField(
        default=list, help_text="Blocs de la copie. Vide si le texte a été réécrit à la main."
    )
    race_kind = models.CharField(max_length=10, choices=RaceKind.choices, blank=True)
    auto = models.BooleanField(
        default=False,
        help_text="Récupération posée par l'app sur un jour vide, retirée s'il se remplit.",
    )
    touched = models.BooleanField(
        default=False, help_text="Ajoutée, déplacée ou modifiée à la main : l'app n'y touche plus."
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


class Usage(models.TextChoices):
    AUTO = "auto", "Proposée dans les plans"
    MANUAL = "manual", "À choisir à la main"
    OFF = "off", "Désactivée"


class Template(models.Model):
    """
    Séance de la banque. Deux cas :

    - `origin` vide : une séance ajoutée par Thibault ;
    - `origin` renseigné : ses réglages sur une séance de `catalog.py`. Tant que `edited` est
      faux, seuls l'usage et le favori viennent d'ici et le contenu reste celui du catalogue.
      Supprimer la ligne rétablit la séance d'origine.
    """

    origin = models.CharField(max_length=40, blank=True)
    edited = models.BooleanField(default=False)
    role = models.CharField(max_length=12, choices=Role.choices)
    title = models.CharField(max_length=120)
    blocks = models.JSONField(default=list)
    phases = models.JSONField(default=list, help_text="Phases où elle sert. Vide : toutes.")
    races = models.JSONField(default=list, help_text="Courses qu'elle prépare. Vide : toutes.")
    gear = models.JSONField(default=list, help_text="Matériel ou lieu utile.")
    usage = models.CharField(max_length=6, choices=Usage.choices, default=Usage.AUTO)
    favorite = models.BooleanField(default=False)
    hard = models.BooleanField(
        null=True, blank=True, help_text="Difficulté imposée. Vide : déduite des blocs."
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["role", "created_at"]
        constraints = [
            models.UniqueConstraint(
                fields=["origin"], condition=~models.Q(origin=""), name="one_template_per_origin"
            )
        ]

    def __str__(self) -> str:
        return self.title


class Benchmarks(models.Model):
    """Repères d'allure, une seule ligne. Tous facultatifs."""

    run_10k = models.FloatField(null=True, blank=True, help_text="Secondes sur 10 km.")
    swim_400 = models.FloatField(null=True, blank=True, help_text="Secondes sur 400 m.")
    ftp = models.PositiveSmallIntegerField(null=True, blank=True, help_text="Watts.")

    class Meta:
        constraints = [
            models.CheckConstraint(condition=models.Q(id=1), name="single_benchmarks_row")
        ]

    def __str__(self) -> str:
        return "Repères"


class Race(models.Model):
    """
    Un dossard : une course prévue ou envisagée. Son poids se déduit (`races.py`) ; `weight`
    n'est rempli que s'il a été imposé à la main.
    """

    class Discipline(models.TextChoices):
        ROAD = "road", "Route"
        TRAIL = "trail", "Trail"
        TRI = "tri", "Triathlon"
        SWIMRUN = "swimrun", "Swimrun"

    class Status(models.TextChoices):
        MAIN = "main", "Principal"
        SIDE = "side", "Secondaire"
        MAYBE = "maybe", "Envisagé"

    class Weight(models.TextChoices):
        LIGHT = "light", "Léger"
        MEDIUM = "medium", "Moyen"
        BIG = "big", "Gros"
        HUGE = "huge", "Très gros"

    class Form(models.TextChoices):
        RUN10 = "run10", "10 km"
        HALF = "half", "Semi-marathon"
        MARATHON = "marathon", "Marathon"
        OTHER = "other", "Autre distance"
        TRAIL = "trail", "Trail"
        TRI_XS = "tri_xs", "Triathlon XS"
        TRI_S = "tri_s", "Triathlon S"
        TRI_M = "tri_m", "Triathlon M"
        TRI_HALF = "tri_half", "Triathlon half (70.3)"
        TRI_L = "tri_l", "Triathlon L"
        TRI_XL = "tri_xl", "Triathlon XL"
        TRI_XXL = "tri_xxl", "Triathlon XXL (Ironman)"
        SWIMRUN = "swimrun", "Swimrun"

    name = models.CharField(max_length=80, blank=True)
    date = models.DateField()
    status = models.CharField(max_length=6, choices=Status.choices)
    discipline = models.CharField(max_length=8, choices=Discipline.choices)
    form = models.CharField(max_length=10, choices=Form.choices)
    distance_km = models.FloatField(null=True, blank=True, help_text="Route et trail.")
    elevation = models.PositiveIntegerField(
        null=True, blank=True, help_text="D+ en mètres. Vide : inconnu."
    )
    swim_m = models.PositiveIntegerField(null=True, blank=True)
    bike_km = models.FloatField(null=True, blank=True)
    run_km = models.FloatField(null=True, blank=True)
    sections = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Swimrun : nombre de sections, pour information."
    )
    goal_seconds = models.PositiveIntegerField(null=True, blank=True, help_text="Temps visé.")
    weight = models.CharField(
        max_length=6, choices=Weight.choices, blank=True, help_text="Imposé. Vide : déduit."
    )
    weekend_minutes = models.PositiveSmallIntegerField(
        null=True, blank=True, help_text="Maximum d'un week-end choc. Vide : aucun week-end choc."
    )
    note = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["date", "id"]

    def __str__(self) -> str:
        return f"{self.date} — {self.name or self.get_form_display()}"
