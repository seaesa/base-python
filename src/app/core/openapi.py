from fastapi.routing import APIRoute


def generate_operation_id(route: APIRoute) -> str:
    """Use the handler function name as operationId.

    Client generators name their methods after it (`list_tasks` -> `listTasks`), so handler
    names must be unique across the whole API. `tests/core/test_openapi.py` enforces this.
    """
    return route.name
