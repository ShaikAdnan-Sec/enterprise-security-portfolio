import csv
import io

import boto3
import pytest
from fastapi.testclient import TestClient
from moto import mock_aws

from app.auth import TokenVerifier
from app.main import MAX_BYTES, create_app

from .fakes import ISSUER, FakeJwks, token

PDF = b"%PDF-1.7\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 32


@pytest.fixture
def stack(pool, monkeypatch):
    monkeypatch.setenv("AWS_ACCESS_KEY_ID", "testing")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "testing")
    monkeypatch.delenv("AWS_SESSION_TOKEN", raising=False)
    with mock_aws():
        s3 = boto3.client("s3", region_name="ap-southeast-5")
        for bucket in ("orvessapay-kyc", "orvessapay-kyc-exports"):
            s3.create_bucket(Bucket=bucket, CreateBucketConfiguration={"LocationConstraint": "ap-southeast-5"})
        app = create_app(pool=pool, verifier=TokenVerifier(None, ISSUER, "orvessapay-api", jwks_client=FakeJwks()), s3=s3,
                         tokens={"compliance-token": "compliance"}, kyc_bucket="orvessapay-kyc", export_bucket="orvessapay-kyc-exports")
        with TestClient(app) as client:
            yield client, s3


def auth(customer_id):
    return {"Authorization": f"Bearer {token(customer_id)}"}


def upload(client, customer_id, content=PDF, document_type="MyKad", filename="id.pdf"):
    return client.post("/v1/kyc/documents", files={"file": (filename, content, "application/pdf")},
                       data={"document_type": document_type}, headers=auth(customer_id))


def test_upload_is_stored_encrypted_under_the_customer_and_listed(stack):
    client, s3 = stack
    response = upload(client, "C0000001")
    assert response.status_code == 201
    document_id = response.json()["document_id"]
    head = s3.head_object(Bucket="orvessapay-kyc", Key=f"kyc/C0000001/{document_id}.pdf")
    assert head["ServerSideEncryption"] == "AES256"
    listed = client.get("/v1/kyc/documents", headers=auth("C0000001")).json()["documents"]
    assert [d["document_id"] for d in listed] == [document_id]
    assert client.get(f"/v1/kyc/documents/{document_id}/content", headers=auth("C0000001")).content == PDF


def test_documents_are_private_to_their_owner(stack):
    client, _ = stack
    document_id = upload(client, "C0000001").json()["document_id"]
    assert client.get(f"/v1/kyc/documents/{document_id}/content", headers=auth("C0000002")).status_code == 404
    assert client.get("/v1/kyc/documents", headers=auth("C0000002")).json()["documents"] == []


def test_content_type_is_checked_from_the_file_itself(stack):
    client, _ = stack
    assert upload(client, "C0000001", content=b"<script>alert(1)</script>", filename="id.pdf").status_code == 415
    png = upload(client, "C0000001", content=PNG, document_type="Selfie", filename="selfie.pdf")
    assert png.status_code == 201
    listed = client.get("/v1/kyc/documents", headers=auth("C0000001")).json()["documents"]
    assert listed[0]["content_type"] == "image/png"


def test_oversized_upload_is_refused(stack):
    client, _ = stack
    assert upload(client, "C0000001", content=PDF + b"0" * MAX_BYTES).status_code == 413


def test_review_and_export_copy_verified_documents_with_a_manifest(stack):
    client, s3 = stack
    verified = upload(client, "C0000001").json()["document_id"]
    pending = upload(client, "C0000002").json()["document_id"]
    staff = {"Authorization": "Bearer compliance-token"}
    assert client.post(f"/internal/documents/{verified}/review", json={"decision": "VERIFIED", "reviewer": "ops.analyst"}, headers=staff).status_code == 200
    assert client.post("/internal/exports", headers={"Authorization": "Bearer wrong"}).status_code == 401
    export = client.post("/internal/exports", headers=staff).json()
    assert export["documents"] == 1
    keys = [o["Key"] for o in s3.list_objects_v2(Bucket="orvessapay-kyc-exports")["Contents"]]
    assert f"{export['prefix']}C0000001/{verified}.pdf" in keys
    assert not any(pending in k for k in keys)
    manifest = s3.get_object(Bucket="orvessapay-kyc-exports", Key=export["prefix"] + "manifest.csv")["Body"].read().decode()
    rows = list(csv.DictReader(io.StringIO(manifest)))
    assert rows[0]["customer_id"] == "C0000001"


def test_review_of_unknown_document(stack):
    client, _ = stack
    response = client.post("/internal/documents/DNOPE/review", json={"decision": "REJECTED", "reviewer": "x"},
                           headers={"Authorization": "Bearer compliance-token"})
    assert response.status_code == 404


def test_staff_can_work_the_review_queue_and_open_documents(stack):
    client, _ = stack
    staff = {"Authorization": "Bearer compliance-token"}
    document_id = upload(client, "C0000003").json()["document_id"]
    queue = client.get("/internal/documents", headers=staff).json()["documents"]
    assert [d["document_id"] for d in queue] == [document_id] and queue[0]["customer_id"] == "C0000003"
    assert client.get("/internal/customers/C0000003/documents", headers=staff).json()["documents"][0]["document_id"] == document_id
    assert client.get(f"/internal/documents/{document_id}/content", headers=staff).content == PDF
    assert client.get(f"/internal/documents/{document_id}/content").status_code == 401
