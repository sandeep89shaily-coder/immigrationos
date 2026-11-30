"""Real local ClamAV integration; deterministic harmless test signature only.

The daemon is started by CI with a local fixture signature database. This
checks actual INSTREAM transport and quarantine/release behavior, not the
current effectiveness of public malware signatures or production security.
"""
import os
import socket

import pytest
from cryptography.fernet import Fernet

from app.malware_scan import scan_bytes, ScannerUnavailable
from app.settings import get_settings
from tests.test_portal import case_with_email, invite, claim

pytestmark = pytest.mark.skipif(
    os.environ.get("IMMIGRATIONOS_LIVE_CLAMD") != "1",
    reason="requires isolated real clamd test daemon",
)

CLEAN = b"Employer: Fictional Company\nEmployment end: 2025-01-01"
MARKER = b"ImmigrationOS harmless scanner integration fixture v1\n"


def test_real_clamd_portal_quarantine_release_and_rejection(api, monkeypatch, tmp_path):
    client, who, _ = api
    cfg = get_settings()
    monkeypatch.setattr(cfg, "uploads_enabled", True)
    monkeypatch.setattr(cfg, "document_encryption_key", Fernet.generate_key().decode())
    monkeypatch.setattr(cfg, "document_storage_root", str(tmp_path))
    monkeypatch.setattr(cfg, "clamav_enabled", True)
    monkeypatch.setattr(cfg, "clamav_host", "127.0.0.1")
    monkeypatch.setattr(cfg, "clamav_port", 3310)
    assert scan_bytes(CLEAN).status == "cleared"
    assert scan_bytes(MARKER).status == "rejected"
    assert scan_bytes(b"x" * 70000).status == "cleared"  # multiple INSTREAM chunks

    org, case = case_with_email(api, "real-scanner")
    staff = dict(who)
    root = f"/api/v1/orgs/{org}/cases/{case}"
    requests = []
    for title in ("Fictional clean evidence", "Fictional signature fixture"):
        r = client.post(root + "/portal/requests", json={
            "title": title, "document_type": "employment_letter"})
        assert r.status_code == 201, r.text
        requests.append(r.json()["id"])
    token = invite(client, org, case)["invite_token"]
    assert claim(client, who, token, sub="real-scan-fictional-client").status_code == 200
    uploads = []
    for request, data in zip(requests, (CLEAN, MARKER)):
        response = client.post(f"/api/v1/client/cases/{case}/requests/{request}/upload",
            files={"file": ("fixture.txt", data, "text/plain")})
        assert response.status_code == 201, response.text
        assert response.json()["scan_status"] == "quarantined"
        uploads.append(response.json())
    who.update(staff)
    clean, flagged = uploads

    def scan_path(row):
        return root + f"/portal/submissions/{row['id']}/scan"

    def download(row):
        return client.get(root + f"/documents/{row['document_id']}/download")

    # Bind an unused local socket (not listening) so connection failure is
    # deterministic without stopping the shared isolated test daemon.
    with socket.socket() as unused:
        unused.bind(("127.0.0.1", 0))
        monkeypatch.setattr(cfg, "clamav_port", unused.getsockname()[1])
        assert client.post(scan_path(clean)).status_code == 503
        assert download(clean).status_code == 423
        with pytest.raises(ScannerUnavailable):
            scan_bytes(CLEAN)
    monkeypatch.setattr(cfg, "clamav_port", 3310)
    result = client.post(scan_path(clean))
    assert result.status_code == 200, result.text
    assert result.json()["scan_status"] == "cleared"
    assert result.json()["scan_engine"] == "clamav-instream"
    assert download(clean).content == CLEAN
    result = client.post(scan_path(flagged))
    assert result.status_code == 200, result.text
    assert result.json()["scan_status"] == "rejected"
    assert download(flagged).status_code == 423
    assert client.post(root + f"/documents/{flagged['document_id']}/extract").status_code == 423
    assert client.post(scan_path(flagged)).status_code == 409
