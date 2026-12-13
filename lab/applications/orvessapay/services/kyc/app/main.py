import csv
import hashlib
import hmac
import io
import os
import secrets
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from typing import Literal

import boto3
from fastapi import Depends, FastAPI, Form, Header, HTTPException, UploadFile
from fastapi.responses import Response
from pydantic import BaseModel

from . import db, logs
from .auth import TokenVerifier, bearer

ALLOWED_TYPES = {"application/pdf": "pdf", "image/jpeg": "jpg", "image/png": "png"}
MAX_BYTES = 10 * 1024 * 1024
DOCUMENT_FIELDS = ("document_id", "document_type", "content_type", "size_bytes", "sha256", "status", "uploaded_at", "reviewed_at")


class Review(BaseModel):
    decision: Literal["VERIFIED", "REJECTED"]
    reviewer: str


def parse_tokens(value):
    tokens = {}
    for item in filter(None, (part.strip() for part in value.split(","))):
        caller, _, token = item.partition("=")
        tokens[token] = caller
    return tokens


def sniff(content):
    if content.startswith(b"%PDF-"):
        return "application/pdf"
    if content.startswith(b"\xff\xd8\xff"):
        return "image/jpeg"
    if content.startswith(b"\x89PNG\r\n\x1a\n"):
        return "image/png"
    return None


def create_app(pool=None, verifier=None, s3=None, tokens=None, kyc_bucket=None, export_bucket=None):
    state = {}

    @asynccontextmanager
    async def lifespan(app):
        logs.configure()
        state["pool"] = pool or db.connect(db.database_url())
        db.migrate(state["pool"])
        state["verifier"] = verifier or TokenVerifier(os.environ["JWKS_URL"], os.environ["TOKEN_ISSUER"], os.environ.get("TOKEN_AUDIENCE", "orvessapay-api"))
        state["s3"] = s3 or boto3.client("s3", endpoint_url=os.environ.get("S3_ENDPOINT_URL") or None)
        state["tokens"] = tokens if tokens is not None else parse_tokens(os.environ.get("SERVICE_TOKENS", ""))
        state["kyc_bucket"] = kyc_bucket or os.environ["KYC_BUCKET"]
        state["export_bucket"] = export_bucket or os.environ["EXPORT_BUCKET"]
        yield
        if pool is None:
            state["pool"].close()

    app = FastAPI(title="OrvessaPay KYC", version="2.3.0", lifespan=lifespan)

    def customer(token: str = Depends(bearer)):
        return state["verifier"].verify(token)["customer_id"]

    def staff(authorization: str = Header(default="")):
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer":
            for known, name in state["tokens"].items():
                if hmac.compare_digest(known, token):
                    return name
        raise HTTPException(status_code=401, detail="unauthorised")

    def own_document(document_id, customer_id):
        with state["pool"].connection() as conn:
            row = conn.execute(f"SELECT {', '.join(DOCUMENT_FIELDS)}, object_key FROM documents WHERE document_id = %s AND customer_id = %s",
                               (document_id, customer_id)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="document not found")
        return dict(zip(DOCUMENT_FIELDS + ("object_key",), row))

    @app.get("/healthz")
    def healthz():
        return {"status": "ok"}

    @app.post("/v1/kyc/documents", status_code=201)
    async def upload(file: UploadFile, document_type: Literal["MyKad", "NRIC", "Passport", "Selfie"] = Form(...),
                     customer_id: str = Depends(customer)):
        content = await file.read(MAX_BYTES + 1)
        if len(content) > MAX_BYTES:
            raise HTTPException(status_code=413, detail="documents must be 10 MB or smaller")
        content_type = sniff(content)
        if content_type is None:
            raise HTTPException(status_code=415, detail="upload a PDF, JPEG or PNG")
        document_id = "D" + secrets.token_hex(8)
        key = f"kyc/{customer_id}/{document_id}.{ALLOWED_TYPES[content_type]}"
        digest = hashlib.sha256(content).hexdigest()
        state["s3"].put_object(Bucket=state["kyc_bucket"], Key=key, Body=content, ContentType=content_type,
                               ServerSideEncryption="AES256", Metadata={"customer-id": customer_id, "sha256": digest})
        with state["pool"].connection() as conn:
            conn.execute(
                """INSERT INTO documents (document_id, customer_id, document_type, object_key, content_type, size_bytes, sha256)
                   VALUES (%s, %s, %s, %s, %s, %s, %s)""",
                (document_id, customer_id, document_type, key, content_type, len(content), digest))
        logs.event("kyc_document_uploaded", customer_id=customer_id, document_id=document_id, document_type=document_type)
        return {"document_id": document_id, "status": "PENDING", "sha256": digest}

    @app.get("/v1/kyc/documents")
    def list_documents(customer_id: str = Depends(customer)):
        with state["pool"].connection() as conn:
            rows = conn.execute(f"SELECT {', '.join(DOCUMENT_FIELDS)} FROM documents WHERE customer_id = %s ORDER BY uploaded_at",
                                (customer_id,)).fetchall()
        return {"documents": [dict(zip(DOCUMENT_FIELDS, r)) for r in rows]}

    @app.get("/v1/kyc/documents/{document_id}/content")
    def download(document_id: str, customer_id: str = Depends(customer)):
        document = own_document(document_id, customer_id)
        body = state["s3"].get_object(Bucket=state["kyc_bucket"], Key=document["object_key"])["Body"].read()
        return Response(content=body, media_type=document["content_type"])

    @app.get("/internal/documents")
    def queue(status: Literal["PENDING", "VERIFIED", "REJECTED"] = "PENDING", limit: int = 50, caller: str = Depends(staff)):
        with state["pool"].connection() as conn:
            rows = conn.execute(f"SELECT {', '.join(DOCUMENT_FIELDS)}, customer_id FROM documents WHERE status = %s ORDER BY uploaded_at LIMIT %s",
                                (status, min(max(limit, 1), 200))).fetchall()
        return {"documents": [dict(zip(DOCUMENT_FIELDS + ("customer_id",), r)) for r in rows]}

    @app.get("/internal/customers/{customer_id}/documents")
    def customer_documents(customer_id: str, caller: str = Depends(staff)):
        with state["pool"].connection() as conn:
            rows = conn.execute(f"SELECT {', '.join(DOCUMENT_FIELDS)} FROM documents WHERE customer_id = %s ORDER BY uploaded_at", (customer_id,)).fetchall()
        return {"documents": [dict(zip(DOCUMENT_FIELDS, r)) for r in rows]}

    @app.get("/internal/documents/{document_id}/content")
    def staff_download(document_id: str, caller: str = Depends(staff)):
        with state["pool"].connection() as conn:
            row = conn.execute("SELECT object_key, content_type, customer_id FROM documents WHERE document_id = %s", (document_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail="document not found")
        body = state["s3"].get_object(Bucket=state["kyc_bucket"], Key=row[0])["Body"].read()
        logs.event("kyc_document_viewed", document_id=document_id, customer_id=row[2], caller=caller)
        return Response(content=body, media_type=row[1])

    @app.post("/internal/documents/{document_id}/review")
    def review(document_id: str, body: Review, caller: str = Depends(staff)):
        with state["pool"].connection() as conn:
            updated = conn.execute(
                "UPDATE documents SET status = %s, reviewer = %s, reviewed_at = now() WHERE document_id = %s RETURNING customer_id",
                (body.decision, body.reviewer, document_id)).fetchone()
        if updated is None:
            raise HTTPException(status_code=404, detail="document not found")
        logs.event("kyc_document_reviewed", document_id=document_id, decision=body.decision, reviewer=body.reviewer, caller=caller)
        return {"document_id": document_id, "status": body.decision}

    @app.post("/internal/exports", status_code=201)
    def export(caller: str = Depends(staff)):
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        export_id = f"EXP-{stamp}"
        prefix = f"exports/{stamp}/"
        with state["pool"].connection() as conn:
            rows = conn.execute(
                "SELECT document_id, customer_id, document_type, object_key, status, uploaded_at FROM documents WHERE status = 'VERIFIED' ORDER BY document_id"
            ).fetchall()
        manifest = io.StringIO()
        writer = csv.writer(manifest)
        writer.writerow(["document_id", "customer_id", "document_type", "status", "uploaded_at", "export_key"])
        for document_id, customer_id, document_type, key, status, uploaded_at in rows:
            target = prefix + key.removeprefix("kyc/")
            state["s3"].copy_object(Bucket=state["export_bucket"], Key=target, CopySource={"Bucket": state["kyc_bucket"], "Key": key})
            writer.writerow([document_id, customer_id, document_type, status, uploaded_at.isoformat(), target])
        state["s3"].put_object(Bucket=state["export_bucket"], Key=prefix + "manifest.csv", Body=manifest.getvalue().encode(),
                               ContentType="text/csv")
        with state["pool"].connection() as conn:
            conn.execute("INSERT INTO exports (export_id, requested_by, bucket, prefix, documents) VALUES (%s, %s, %s, %s, %s)",
                         (export_id, caller, state["export_bucket"], prefix, len(rows)))
        logs.event("kyc_export_created", export_id=export_id, documents=len(rows), caller=caller)
        return {"export_id": export_id, "bucket": state["export_bucket"], "prefix": prefix, "documents": len(rows)}

    return app


app = create_app()
