from app.schemas.credito import SimulacionCreditoRequest
from app.services.credito_service import simular_credito


def test_simular_credito_genera_cronograma_sin_saldo_negativo():
    result = simular_credito(SimulacionCreditoRequest(monto=10000, plazo_meses=12, tea=0.24))

    assert result.tem > 0
    assert len(result.cronograma) == 12
    assert result.cronograma[-1].saldo == 0
    assert result.total_pagar > result.monto
