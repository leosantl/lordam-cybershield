# backend/tests/unit/test_detection_rules.py
from app.core.detection_rules import DETECTION_RULES


def test_detection_rules_cover_login_mfa_and_api_key_bursts():
    names = {r.rule_name for r in DETECTION_RULES}
    assert names == {
        "auth.login_failed.burst",
        "auth.mfa_failed.burst",
        "auth.api_key_invalid.burst",
        # SOAR: regras-irmas por entidade (ver app/core/soar_actions.py).
        "auth.mfa_failed.burst_per_user",
        "auth.api_key_invalid.burst_per_key",
        "auth.login_failed.burst_per_user",
    }


def test_detection_rules_use_threshold_5_in_10_minutes():
    for rule in DETECTION_RULES:
        assert rule.threshold == 5
        assert rule.window_minutes == 10


def test_auth_token_invalid_has_no_rule():
    # auth.token_invalid e naturalmente ruidoso (tokens expiram o tempo
    # todo em uso normal) -- fora de escopo da v1 (YAGNI do design).
    assert not any(r.event_type == "auth.token_invalid" for r in DETECTION_RULES)


def test_tenant_wide_rules_have_no_subject_path_or_action():
    tenant_wide = {"auth.login_failed.burst", "auth.mfa_failed.burst", "auth.api_key_invalid.burst"}
    for rule in DETECTION_RULES:
        if rule.rule_name in tenant_wide:
            assert rule.subject_path is None
            assert rule.action is None


def test_soar_rules_have_subject_path_and_action():
    by_name = {r.rule_name: r for r in DETECTION_RULES}

    mfa_rule = by_name["auth.mfa_failed.burst_per_user"]
    assert mfa_rule.subject_path == "user_id"
    assert mfa_rule.action is not None

    api_key_rule = by_name["auth.api_key_invalid.burst_per_key"]
    assert api_key_rule.subject_path == "api_key_id"
    assert api_key_rule.action is not None

    login_rule = by_name["auth.login_failed.burst_per_user"]
    assert login_rule.subject_path == "user_id"
    assert login_rule.action is not None
