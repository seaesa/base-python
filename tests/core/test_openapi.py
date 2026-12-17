from collections import Counter

from app.main import create_app


def test_operation_ids_are_unique() -> None:
    schema = create_app().openapi()
    ids = [op["operationId"] for path in schema["paths"].values() for op in path.values()]
    duplicates = [name for name, count in Counter(ids).items() if count > 1]
    assert not duplicates, f"Rename route handlers, operationIds must be unique: {duplicates}"


def test_schemas_use_camel_case() -> None:
    schema = create_app().openapi()
    props = schema["components"]["schemas"]["TaskRead"]["properties"]
    assert "createdAt" in props
    assert "created_at" not in props


# Every operation a caller reaches without a token. A new public route fails this test until it is
# added here on purpose (security review), so an endpoint never goes public by a missed dependency.
PUBLIC_OPERATIONS = {
    "live_check",
    "health_check",
    "register",
    "login",
    "refresh_token",
    "logout",
    "verify_email",
    "resend_verification",
    "forgot_password",
    "reset_password",
}


def test_only_reviewed_routes_are_public() -> None:
    schema = create_app().openapi()
    public = {
        op["operationId"]
        for path in schema["paths"].values()
        for op in path.values()
        if "security" not in op
    }
    assert public == PUBLIC_OPERATIONS
