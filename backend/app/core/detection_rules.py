# backend/app/core/detection_rules.py
from dataclasses import dataclass


@dataclass(frozen=True)
class DetectionRule:
    rule_name: str
    event_type: str
    threshold: int
    window_minutes: int


# Lista fixa (hardcoded) de regras de limiar da v1 -- ver design da Fase 3,
# secao "Regras fixas". auth.token_invalid fica fora: e naturalmente
# ruidoso em uso normal, sem sinal real de ataque.
DETECTION_RULES: list[DetectionRule] = [
    DetectionRule(rule_name="auth.login_failed.burst", event_type="auth.login_failed", threshold=5, window_minutes=10),
    DetectionRule(rule_name="auth.mfa_failed.burst", event_type="auth.mfa_failed", threshold=5, window_minutes=10),
    DetectionRule(rule_name="auth.api_key_invalid.burst", event_type="auth.api_key_invalid", threshold=5, window_minutes=10),
]
