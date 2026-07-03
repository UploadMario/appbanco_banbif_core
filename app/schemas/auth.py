from pydantic import BaseModel, Field

from app.core.permissions import Role


class LoginRequest(BaseModel):
    identifier: str = Field(min_length=3, max_length=20, examples=["40118120", "ASESOR001"])
    password: str = Field(min_length=6, max_length=128)


class AuthenticatedUser(BaseModel):
    user_id: str
    role: Role
    display_name: str
    documento: str | None = None
    codigo_empleado: str | None = None
    email: str | None = None
    cliente_id: str | None = None
    asesor_id: str | None = None
    db_scope: str | None = None


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: AuthenticatedUser
