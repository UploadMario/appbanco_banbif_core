import pytest
from pydantic import ValidationError

from app.api.v1.cliente_routes import router
from app.schemas.banking import PagoCreditoCreate


def test_pago_credito_schema_requires_positive_amount():
    with pytest.raises(ValidationError):
        PagoCreditoCreate(credito_id="credito-1", monto=0)


def test_pago_credito_schema_accepts_installment_payment():
    payload = PagoCreditoCreate(credito_id="credito-1", numero_cuota=1, monto=350.75)

    assert payload.credito_id == "credito-1"
    assert payload.numero_cuota == 1
    assert payload.monto == 350.75


def test_cliente_payment_endpoint_is_registered():
    routes = {(route.path, next(iter(route.methods))) for route in router.routes}

    assert ("/clientes/me/pagos-credito", "POST") in routes
