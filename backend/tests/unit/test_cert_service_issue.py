from app.services.cert_service import issue_dev_certificate

def test_issue_dev_certificate_returns_pem_and_expiry():
    cert = issue_dev_certificate(common_name="tenant-a.lordam.local", valid_days=90)
    assert cert.pem.startswith("-----BEGIN CERTIFICATE-----")
    assert cert.not_valid_after > cert.not_valid_before
