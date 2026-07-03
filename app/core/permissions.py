from enum import StrEnum


class Role(StrEnum):
    cliente = "CLIENTE"
    asesor = "ASESOR"
    supervisor = "SUPERVISOR"
    admin = "ADMIN"
    superadmin = "SUPERADMIN"
    auditor = "AUDITOR"


PERMISSIONS: dict[Role, set[str]] = {
    Role.cliente: {
        "clientes:read-own",
        "clientes:create-solicitud",
        "creditos:read-own",
    },
    Role.asesor: {
        "ventas:read-cartera",
        "ventas:manage-visita",
        "ventas:manage-solicitud",
    },
    Role.supervisor: {
        "admin:review-solicitud",
        "admin:approve-solicitud",
        "admin:reports",
        "sync:read",
    },
    Role.admin: {
        "admin:review-solicitud",
        "admin:approve-solicitud",
        "admin:users",
        "admin:reports",
        "sync:read",
        "sync:promote",
    },
    Role.superadmin: {
        "admin:review-solicitud",
        "admin:approve-solicitud",
        "admin:users",
        "admin:reports",
        "admin:global-config",
        "sync:read",
        "sync:promote",
        "audit:read",
    },
    Role.auditor: {
        "admin:reports",
        "sync:read",
        "audit:read",
    },
}


def has_permission(role: Role, permission: str) -> bool:
    if role in {Role.admin, Role.superadmin}:
        return True
    return permission in PERMISSIONS.get(role, set())
