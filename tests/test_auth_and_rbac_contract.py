from fastapi import HTTPException

from app.core.dependencies import require_roles
from app.core.permissions import Role
from app.schemas.auth import AuthenticatedUser


def test_rbac_forbidden_for_cliente_in_admin_dependency():
    dependency = require_roles(Role.admin)
    user = AuthenticatedUser(user_id="u1", role=Role.cliente, display_name="Cliente")

    try:
        dependency(user)
    except HTTPException as exc:
        assert exc.status_code == 403
    else:
        raise AssertionError("Expected 403 for CLIENTE")


def test_rbac_allows_admin():
    dependency = require_roles(Role.admin)
    user = AuthenticatedUser(user_id="u1", role=Role.admin, display_name="Admin")

    assert dependency(user) == user
