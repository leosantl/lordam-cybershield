# backend/tests/unit/test_dashboard_schemas.py
import pytest
from pydantic import ValidationError

from app.schemas.dashboard import AlertCounts, DashboardSummaryOut, NotificationCounts


def test_alert_counts_defaults_to_zero():
    counts = AlertCounts()
    assert counts.aberto == 0
    assert counts.reconhecido == 0
    assert counts.resolvido == 0


def test_notification_counts_defaults_to_zero():
    counts = NotificationCounts()
    assert counts.pendente == 0
    assert counts.enviado == 0
    assert counts.falhou == 0
    assert counts.falhou_definitivo == 0


def test_alert_counts_rejects_unexpected_status_instead_of_silently_dropping_it():
    # Pydantic v2 ignora chaves extras por padrao -- sem extra="forbid" este
    # teste passaria com o status desconhecido simplesmente descartado, o
    # que mascararia um bug em vez de quebrar visivelmente.
    with pytest.raises(ValidationError):
        AlertCounts(**{"aberto": 1, "status_desconhecido": 99})


def test_notification_counts_rejects_unexpected_status_instead_of_silently_dropping_it():
    with pytest.raises(ValidationError):
        NotificationCounts(**{"enviado": 1, "status_desconhecido": 99})


def test_dashboard_summary_out_roundtrip_with_siem_available():
    summary = DashboardSummaryOut(
        alerts=AlertCounts(aberto=2, reconhecido=1, resolvido=3),
        notifications=NotificationCounts(pendente=1, enviado=4),
        siem_event_count=42,
    )
    assert summary.period_hours == 24
    assert summary.siem_unavailable is False
    assert summary.alerts.aberto == 2
    assert summary.notifications.enviado == 4
    assert summary.siem_event_count == 42


def test_dashboard_summary_out_allows_siem_event_count_none_when_unavailable():
    summary = DashboardSummaryOut(
        alerts=AlertCounts(), notifications=NotificationCounts(),
        siem_event_count=None, siem_unavailable=True,
    )
    assert summary.siem_event_count is None
    assert summary.siem_unavailable is True
