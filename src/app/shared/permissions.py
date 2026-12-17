"""Who may do what. Endpoints check permissions, never roles. Which role holds which permission
is a Casbin RBAC policy (`rbac/policy.csv`, model `rbac/model.conf`): members work on their own
tasks, managers also see everyone's, admins manage users and inherit both. Both enums are published
through OpenAPI, so a client gates UI with the same vocabulary."""

from enum import StrEnum
from functools import cache
from pathlib import Path

import casbin

_RBAC = Path(__file__).with_name("rbac")


class Role(StrEnum):
    ADMIN = "admin"
    MANAGER = "manager"
    MEMBER = "member"


class Permission(StrEnum):
    USERS_READ = "users:read"
    USERS_MANAGE = "users:manage"
    TASKS_WRITE = "tasks:write"
    TASKS_READ_ALL = "tasks:read-all"


@cache
def _enforcer() -> casbin.Enforcer:
    return casbin.Enforcer(str(_RBAC / "model.conf"), str(_RBAC / "policy.csv"))


def has_permission(role: Role | None, permission: Permission) -> bool:
    return role is not None and _enforcer().enforce(Role(role).value, permission.value)


def permissions_for(role: Role | None) -> frozenset[Permission]:
    """Every permission the role grants, inherited ones included; none without a role."""
    if role is None:
        return frozenset()
    rules = _enforcer().get_implicit_permissions_for_user(Role(role).value)
    return frozenset(Permission(rule[1]) for rule in rules)
