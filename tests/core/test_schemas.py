"""Input the database cannot hold is a 422 at the edge, and the contract says so."""

from httpx import AsyncClient

from app.modules.tasks.schemas import TaskUpdate


async def test_patch_me_full_name_null_is_validation_error(auth_client: AsyncClient) -> None:
    response = await auth_client.patch("/users/me", json={"fullName": None})

    assert response.status_code == 422
    details = response.json()["errors"]
    assert details[0]["field"] == "fullName"
    assert details[0]["code"] == "null_not_allowed"


async def test_text_with_nul_is_validation_error(auth_client: AsyncClient) -> None:
    response = await auth_client.patch("/users/me", json={"fullName": "a\u0000b"})

    assert response.status_code == 422
    assert response.json()["errors"][0]["code"] == "nul_not_allowed"


async def test_a_bare_number_is_not_a_date(auth_client: AsyncClient) -> None:
    response = await auth_client.post("/tasks", json={"title": "Pay", "dueAt": 0})

    assert response.status_code == 422
    assert response.json()["errors"][0]["field"] == "dueAt"


def test_a_not_null_field_is_documented_without_null() -> None:
    properties = TaskUpdate.model_json_schema(by_alias=True)["properties"]

    assert properties["title"]["type"] == "string"
    assert "anyOf" not in properties["title"]
    assert "default" not in properties["title"]
    # dueAt stays nullable: null clears the due date.
    assert {"type": "null"} in properties["dueAt"]["anyOf"]
