# backend/app/core/detection_rules.py
from dataclasses import dataclass
from typing import Awaitable, Callable

from app.core.soar_actions import (
    revoke_api_key_on_invalid_burst,
    suspend_user_on_login_failed_burst,
    suspend_user_on_mfa_burst,
)


@dataclass(frozen=True)
class DetectionRule:
    rule_name: str
    event_type: str
    threshold: int
    window_minutes: int
    # SOAR: quando setado, a regra e avaliada POR ENTIDADE -- agrupada por
    # detail->>subject_path em vez de por tenant inteiro (ver
    # app/jobs/detection_job.py::evaluate_rule_for_tenant_per_subject).
    # Cada entidade que atinge o limiar ganha seu proprio Alert
    # (Alert.subject_id), e `action` e chamado uma unica vez, na CRIACAO
    # desse alerta -- nunca de novo enquanto ele seguir aberto.
    subject_path: str | None = None
    action: Callable[..., Awaitable[None]] | None = None


# Lista fixa (hardcoded) de regras de limiar da v1 -- ver design da Fase 3,
# secao "Regras fixas". auth.token_invalid fica fora: e naturalmente
# ruidoso em uso normal, sem sinal real de ataque.
DETECTION_RULES: list[DetectionRule] = [
    DetectionRule(rule_name="auth.login_failed.burst", event_type="auth.login_failed", threshold=5, window_minutes=10),
    DetectionRule(rule_name="auth.mfa_failed.burst", event_type="auth.mfa_failed", threshold=5, window_minutes=10),
    DetectionRule(rule_name="auth.api_key_invalid.burst", event_type="auth.api_key_invalid", threshold=5, window_minutes=10),
    # Regras SOAR por entidade (ver app/core/soar_actions.py). Mesmo
    # threshold/window das regras-irmas acima -- o mesmo "5 em 10 minutos"
    # ja calibrado para elas, so que avaliado por usuario/chave em vez de
    # por tenant inteiro. detail->>'user_id' e detail->>'api_key_id' ja
    # sao gravados pelos pontos de captura (app/api/v1/auth.py::mfa_verify
    # e app/services/api_key_service.py::authenticate_api_key).
    DetectionRule(
        rule_name="auth.mfa_failed.burst_per_user", event_type="auth.mfa_failed",
        threshold=5, window_minutes=10, subject_path="user_id", action=suspend_user_on_mfa_burst,
    ),
    DetectionRule(
        rule_name="auth.login_failed.burst_per_user", event_type="auth.login_failed",
        threshold=5, window_minutes=10, subject_path="user_id", action=suspend_user_on_login_failed_burst,
    ),
    DetectionRule(
        rule_name="auth.api_key_invalid.burst_per_key", event_type="auth.api_key_invalid",
        threshold=5, window_minutes=10, subject_path="api_key_id", action=revoke_api_key_on_invalid_burst,
    ),
]
