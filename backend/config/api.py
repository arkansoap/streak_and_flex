"""
Point d'entrée de l'API (django-ninja).

Une seule instance `NinjaAPI`, un router par app. La doc interactive OpenAPI
est servie sur /api/docs. Les erreurs métier remontent en `{"detail": "..."}`.

L'API est fermée par défaut : `auth=SessionAuth()` s'applique à toutes les routes, une
nouvelle route est donc protégée sans rien faire. Les exceptions le disent (`auth=None`).
La documentation, qui décrit toute l'API, est réservée au compte administrateur.
"""

from django.contrib.admin.views.decorators import staff_member_required
from django.http import HttpRequest
from ninja import NinjaAPI
from ninja.errors import AuthenticationError
from ninja.errors import ValidationError as NinjaValidationError
from ninja.security import SessionAuth

from accounts.api import router as auth_router
from agenda.api import agenda_router, google_router
from contracts.api import router as contracts_router
from contracts.services import ContractError
from streaks.api import router as streaks_router
from streaks.services import StreakError
from tasks.api import router as tasks_router
from tasks.services import TaskError
from training.api import router as training_router
from training.bank import BankError, UnknownTemplate
from training.races import RaceError
from training.services import TrainingError

api = NinjaAPI(
    title="Streak & Flex API",
    version="1",
    description="Suivi de streaks et de projets persos.",
    auth=SessionAuth(),
    docs_decorator=staff_member_required,
)

api.add_router("/auth", auth_router, tags=["auth"])
api.add_router("/streaks", streaks_router, tags=["streaks"])
api.add_router("/contracts", contracts_router, tags=["contracts"])
api.add_router("/tasks", tasks_router, tags=["tasks"])
api.add_router("/training", training_router, tags=["training"])
api.add_router("/google", google_router, tags=["google"])
api.add_router("/agenda", agenda_router, tags=["agenda"])


@api.exception_handler(AuthenticationError)
def on_authentication_error(request: HttpRequest, exc: AuthenticationError):
    """Pas de session, ou session expirée → 401 : le front affiche l'écran de connexion."""
    return api.create_response(request, {"detail": "Connexion requise."}, status=401)


@api.exception_handler(StreakError)
def on_streak_error(request: HttpRequest, exc: StreakError):
    """Une règle métier violée (date future, niveau inconnu…) → 400 lisible."""
    return api.create_response(request, {"detail": str(exc)}, status=400)


@api.exception_handler(TaskError)
def on_task_error(request: HttpRequest, exc: TaskError):
    return api.create_response(request, {"detail": str(exc)}, status=400)


@api.exception_handler(TrainingError)
def on_training_error(request: HttpRequest, exc: TrainingError):
    """Plan impossible ou règle d'entraînement violée → 400 lisible."""
    return api.create_response(request, {"detail": str(exc)}, status=400)


@api.exception_handler(BankError)
def on_bank_error(request: HttpRequest, exc: BankError):
    return api.create_response(request, {"detail": str(exc)}, status=400)


@api.exception_handler(RaceError)
def on_race_error(request: HttpRequest, exc: RaceError):
    return api.create_response(request, {"detail": str(exc)}, status=400)


@api.exception_handler(UnknownTemplate)
def on_unknown_template(request: HttpRequest, exc: UnknownTemplate):
    return api.create_response(
        request, {"detail": "Séance introuvable dans la banque."}, status=404
    )


@api.exception_handler(ContractError)
def on_contract_error(request: HttpRequest, exc: ContractError):
    """Une règle de contrat violée (terme verrouillé, bilan trop tôt…) → 400 lisible."""
    return api.create_response(request, {"detail": str(exc)}, status=400)


@api.get("/health", auth=None, tags=["meta"], summary="Vérifie que l'API répond")
def health(request: HttpRequest):
    return {"status": "ok"}


@api.exception_handler(NinjaValidationError)
def on_validation_error(request: HttpRequest, exc: NinjaValidationError):
    """Garde le format Ninja (`detail` = liste d'erreurs) mais en 400 plutôt que 422."""
    return api.create_response(request, {"detail": exc.errors}, status=400)
