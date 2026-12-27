import pytest

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from app.api.brand_dependencies import get_brand_config_service
from app.api.routes.ops import router
from app.core.config import settings
from app.schemas.brand_management import BrandPolicyUpdate
from app.services.ops_service import OpsConflictError, OpsNotFoundError


TOKEN = "brand-management-test-token"
REVISION = "a" * 64


def body(**updates):
    return {
        "tone": "friendly",
        "allowed_actions": ["REATTEMPT"],
        "languages": ["hi", "en"],
        "expected_revision": REVISION,
        **updates,
    }


@pytest.mark.parametrize("updates", [
    {"tone": "informal"},
    {"allowed_actions": ["REFUND"]},
    {"languages": []},
    {"languages": ["en", "en"]},
    {"languages": ["fr"]},
    {"expected_revision": "bad"},
    {"tenant_id": "spoofed"},
])
def test_invalid_policy(updates):
    with pytest.raises(ValidationError):
        BrandPolicyUpdate.model_validate(body(**updates))


@pytest.mark.parametrize("field", ["tone", "allowed_actions", "languages", "expected_revision"])
def test_put_requires_complete_policy(field):
    payload = body()
    del payload[field]
    with pytest.raises(ValidationError):
        BrandPolicyUpdate.model_validate(payload)


def test_opt_out_is_always_allowed():
    policy = BrandPolicyUpdate.model_validate(body(allowed_actions=[]))
    assert policy.allows_action("OPT_OUT")
    assert not policy.allows_action("REATTEMPT")
    assert policy.default_language == "en"


class FakeService:
    async def list_brands(self):
        return [{"brand": "Test Brand", "configured": False}]

    async def get_config(self, brand):
        if brand != "Test Brand":
            raise OpsNotFoundError("Brand not found")
        return {
            "brand": brand, "configured": False, "valid": True,
            "revision": REVISION,
            "policy": {
                "tone": "professional",
                "allowed_actions": ["OPT_OUT", "REATTEMPT"],
                "languages": ["en", "hi"],
            },
        }

    async def update_config(self, brand, request):
        if brand != "Test Brand":
            raise OpsNotFoundError("Brand not found")
        if request.expected_revision != REVISION:
            raise OpsConflictError("Brand policy changed. Reload settings before saving.")
        return {
            "brand": brand, "configured": True, "valid": True,
            "revision": "b" * 64,
            "policy": {
                "tone": request.tone,
                "allowed_actions": sorted({a.value for a in request.allowed_actions} | {"OPT_OUT"}),
                "languages": list(request.languages),
            },
        }


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(settings, "OPS_API_TOKEN", SecretStr(TOKEN))
    app = FastAPI()
    app.include_router(router)
    app.dependency_overrides[get_brand_config_service] = lambda: FakeService()
    with TestClient(app) as test_client:
        yield test_client


HEADERS = {"Authorization": f"Bearer {TOKEN}"}
PATH = "/api/ops/brand-config"
PARAMS = {"brand": "Test Brand"}


def test_auth_required(client):
    assert client.get("/api/ops/brands").status_code == 401
    assert client.get(PATH, params=PARAMS).status_code == 401
    assert client.put(PATH, params=PARAMS, json=body()).status_code == 401


def test_api_list_and_get(client):
    response = client.get("/api/ops/brands", headers=HEADERS)
    assert response.status_code == 200
    assert response.json() == [{"brand": "Test Brand", "configured": False}]
    assert response.headers["Cache-Control"] == "no-store"
    response = client.get(PATH, params=PARAMS, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["revision"] == REVISION


def test_api_put(client):
    response = client.put(PATH, params=PARAMS, headers=HEADERS, json=body())
    assert response.status_code == 200
    assert response.json()["configured"] is True
    assert response.json()["policy"]["allowed_actions"] == ["OPT_OUT", "REATTEMPT"]


def test_api_errors(client):
    assert client.get(PATH, params={"brand": "Unknown"}, headers=HEADERS).status_code == 404
    assert client.put(PATH, params=PARAMS, headers=HEADERS,
                      json=body(expected_revision="b" * 64)).status_code == 409
    response = client.put(PATH, params=PARAMS, headers=HEADERS, json=body(tenant_id="spoofed"))
    assert response.status_code == 422
    assert response.json() == {"detail": "Invalid request"}
