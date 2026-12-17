from typing import Any

from fastapi import FastAPI
from fastapi.routing import APIRoute


def generate_operation_id(route: APIRoute) -> str:
    """Use the handler function name as operationId.

    Client generators name their methods after it (`list_tasks` -> `listTasks`), so handler
    names must be unique across the whole API. `tests/core/test_openapi.py` enforces this.
    """
    return route.name


def document_problem_errors(app: FastAPI, media_type: str) -> None:
    """Document 4xx/5xx bodies under the media type the error handlers send.

    FastAPI puts every response model under `application/json`; clients and contract tests
    must see `application/problem+json` (RFC 9457) for errors.
    """
    build = app.openapi

    def openapi() -> dict[str, Any]:  # pyright: ignore[reportExplicitAny] -- OpenAPI is free-form JSON
        if app.openapi_schema:
            return app.openapi_schema
        schema = build()
        for path in schema.get("paths", {}).values():
            for operation in path.values():
                for code, response in operation.get("responses", {}).items():
                    content = response.get("content", {})
                    if code[0] in "45" and "application/json" in content:
                        content[media_type] = content.pop("application/json")
        return schema

    # FastAPI documents replacing app.openapi as the way to customise the schema.
    setattr(app, "openapi", openapi)  # noqa: B010 -- mypy refuses assigning to a method
