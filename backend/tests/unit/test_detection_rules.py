# backend/tests/unit/test_detection_rules.py
from app.core.detection_rules import DETECTION_RULES


def test_detection_rules_cover_login_mfa_and_api_key_bursts():
    names = {r.rule_name for r in DETECTION_RULES}
    assert names == {
        "auth.login_failed.burst",
        "auth.mfa_failed.burst",
        "auth.api_key_invalid.burst",
    }


def test_detection_rules_use_threshold_5_in_10_minutes():
    for rule in DETECTION_RULES:
        assert rule.threshold == 5
        assert rule.window_minutes == 10


def test_auth_token_invalid_has_no_rule():
    # auth.token_invalid e naturalmente ruidoso (tokens expiram o tempo
    # todo em uso normal) -- fora de escopo da v1 (YAGNI do design).
    assert not any(r.event_type == "auth.token_invalid" for r in DETECTION_RULES)
