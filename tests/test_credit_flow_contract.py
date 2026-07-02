from app.schemas.credito import SimulacionCreditoRequest
from app.services.credito_service import simular_credito


def test_credit_simulation_has_french_schedule():
    result = simular_credito(SimulacionCreditoRequest(monto=10000, plazo_meses=12, tea=0.24))

    assert result.tem > 0
    assert result.cuota > 0
    assert len(result.cronograma) == 12
    assert result.cronograma[-1].saldo == 0
    assert round(sum(item.capital for item in result.cronograma), 2) == 10000
