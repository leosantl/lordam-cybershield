# backend/app/services/cert_service.py
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID

@dataclass
class IssuedCertificate:
    pem: str
    not_valid_before: datetime
    not_valid_after: datetime

def issue_dev_certificate(common_name: str, valid_days: int = 90) -> IssuedCertificate:
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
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
