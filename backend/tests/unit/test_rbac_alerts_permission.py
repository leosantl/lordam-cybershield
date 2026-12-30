from app.core.rbac import ROLE_PERMISSIONS


def test_administrador_and_analista_have_alerts_manage():
    assert "alerts.manage" in ROLE_PERMISSIONS["administrador"]
    assert "alerts.manage" in ROLE_PERMISSIONS["analista"]


def test_cliente_does_not_have_alerts_manage():
    assert "alerts.manage" not in ROLE_PERMISSIONS["cliente"]
