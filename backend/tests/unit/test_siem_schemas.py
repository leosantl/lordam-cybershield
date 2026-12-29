# backend/tests/unit/test_siem_schemas.py
from datetime import datetime, timezone

from app.schemas.siem import SiemEventOut, SiemEventsResponse


def test_siem_event_out_accepts_audit_and_security_sources():
    audit_event = SiemEventOut(id="1", source="audit", event_type="user.create",
                                created_at=datetime.now(timezone.utc), detail=None)
    security_event = SiemEventOut(id="2", source="security", event_type="auth.login_failed",
                                   created_at=datetime.now(timezone.utc), detail={"attempt": 1})
    response = SiemEventsResponse(items=[audit_event, security_event], total=2)
    assert response.total == 2
    assert {e.source for e in response.items} == {"audit", "security"}
