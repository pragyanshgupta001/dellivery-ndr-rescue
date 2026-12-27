from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr

from app.api.routes.ops import router
from app.api.demo_access import DEMO_CODE
from app.core.config import settings


def test_demo_reads_and_blocks_mutations(monkeypatch):
    monkeypatch.setattr(settings, "OPS_DEMO_ENABLED", True)
    monkeypatch.setattr(settings, "OPS_API_TOKEN", SecretStr("private-test-admin"))
    app = FastAPI()
    app.include_router(router)
    headers = {"Authorization": f"Bearer {DEMO_CODE}"}
    with TestClient(app) as client:
        metrics = client.get("/api/ops/metrics", headers=headers)
        assert metrics.status_code == 200
        assert metrics.json()["total_ndrs"] == 6
        assert client.get("/api/ops/metrics").status_code == 401
        rows = client.get("/api/ops/ndrs", headers=headers).json()["items"]
        assert len(rows) == 6
        assert all(row["awb"].startswith("DEMO-") for row in rows)
        row = next(r for r in rows if r["conversation_id"])
        convo = row["conversation_id"]
        assert client.get(f"/api/ops/conversations/{convo}", headers=headers).status_code == 200
        assert client.get(f"/api/ops/shipments/{row['shipment_id']}/timeline", headers=headers).status_code == 200
        assert client.get("/api/ops/brands", headers=headers).status_code == 200
        assert client.get("/api/ops/brand-config", params={"brand": row["brand"]}, headers=headers).status_code == 200
        for operation, body in (("takeover", None), ("release", None), ("messages", {"text": "hello"}),
                                ("customer-session", None)):
            response = client.post(f"/api/ops/conversations/{convo}/{operation}", headers=headers, json=body)
            assert response.status_code == 403
        response = client.put("/api/ops/brand-config", params={"brand": row["brand"]}, headers=headers,
                              json={"tone":"friendly","allowed_actions":["REATTEMPT"],"languages":["en"],"expected_revision":"0"*64})
        assert response.status_code == 403
        assert client.get("/api/ops/conversations/00000000-0000-0000-0000-000000000000", headers=headers).status_code == 404


def test_demo_is_opt_in(monkeypatch):
    monkeypatch.setattr(settings, "OPS_DEMO_ENABLED", False)
    monkeypatch.setattr(settings, "OPS_API_TOKEN", SecretStr("private-test-admin"))
    app = FastAPI()
    app.include_router(router)
    with TestClient(app) as client:
        assert client.get("/api/ops/metrics", headers={"Authorization": f"Bearer {DEMO_CODE}"}).status_code == 401
