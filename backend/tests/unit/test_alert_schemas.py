# backend/tests/unit/test_alert_schemas.py
from datetime import datetime, timezone

import pytest
from pydantic import ValidationError

from app.schemas.alert import AlertOut, AlertsResponse, AlertUpdate


def test_alert_update_accepts_reconhecido_and_resolvido():
    assert AlertUpdate(status="reconhecido").status == "reconhecido"
    assert AlertUpdate(status="resolvido").status == "resolvido"


def test_alert_update_rejects_aberto():
    # Ciclo de vida do design: aberto -> reconhecido/resolvido. So o job de
    # deteccao atribui "aberto" (na criacao) -- nunca a API.
    with pytest.raises(ValidationError):
        AlertUpdate(status="aberto")


def test_alert_out_and_alerts_response_roundtrip():
    now = datetime.now(timezone.utc)
    alert = AlertOut(
        id="1", rule_name="auth.login_failed.burst", status="aberto", event_count=5,
        window_minutes=10, first_seen=now, last_seen=now, created_at=now,
        resolved_at=None, resolved_by=None,
    )
    response = AlertsResponse(items=[alert], total=1)
    assert response.total == 1
