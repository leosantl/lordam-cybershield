# backend/app/services/cert_service.py
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from sqlalchemy.ext.asyncio import AsyncSession
from app.core.audit import write_audit_event

@dataclass
class IssuedCertificate:
    pem: str
    not_valid_before: datetime
    not_valid_after: datetime

def issue_dev_certificate(common_name: str, valid_days: int = 90) -> IssuedCertificate:
    # 3072 bits (nao 2048): achado do novo job de SAST (PR que o introduziu)
    # -- 2048 e so "aceitavel para legado" nas recomendacoes atuais de RSA.
    key = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, common_name)])
    not_before = datetime.now(timezone.utc)
    not_after = not_before + timedelta(days=valid_days)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject).issuer_name(issuer).public_key(key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(not_before).not_valid_after(not_after)
        .sign(key, hashes.SHA256())
    )
    pem = cert.public_bytes(serialization.Encoding.PEM).decode()
    return IssuedCertificate(pem=pem, not_valid_before=not_before, not_valid_after=not_after)


ALERT_THRESHOLD_DAYS = 30

async def check_certificate_expiry_and_alert(session: AsyncSession, *, tenant_id: str, actor_user_id: str,
                                               common_name: str, not_valid_after: datetime) -> bool:
    days_left = (not_valid_after - datetime.now(timezone.utc)).days
    if days_left <= ALERT_THRESHOLD_DAYS:
        await write_audit_event(session, tenant_id=tenant_id, actor_user_id=actor_user_id,
                                 action="certificate.expiry_warning", resource_type="certificate",
                                 payload={"common_name": common_name, "days_left": days_left})
        return True
    return False
