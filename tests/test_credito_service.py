from app.schemas.credito import SimulacionCreditoRequest
from app.services.credito_service import simular_credito


def test_simular_credito_genera_cronograma_sin_saldo_negativo():
    result = simular_credito(SimulacionCreditoRequest(monto=10000, plazo_meses=12, tea=0.24))

    assert result.tem > 0
    assert len(result.cronograma) == 12
    assert result.cronograma[-1].saldo == 0
    assert result.total_pagar > result.monto


def test_simular_prestamo_personal_usa_tcea_referencial_y_advierte():
    result = simular_credito(
        SimulacionCreditoRequest(
            monto=10000,
            plazo_meses=24,
            tcea=0.2136,
            producto_codigo="PRESTAMO_PERSONAL",
        )
    )

    assert result.tipo_tasa == "TCEA_REFERENCIAL"
    assert result.tcem > 0
    assert result.tcea == 0.2136
    assert "simulación es referencial" in result.advertencia
    assert result.cronograma[-1].saldo == 0
