from math import pow

from app.schemas.credito import CronogramaItem, SimulacionCreditoRequest, SimulacionCreditoResponse


def _money(value: float) -> float:
    return round(value + 0.0000001, 2)


def simular_credito(payload: SimulacionCreditoRequest) -> SimulacionCreditoResponse:
    tem = pow(1 + payload.tea, 1 / 12) - 1
    cuota = payload.monto * tem / (1 - pow(1 + tem, -payload.plazo_meses))

    saldo = payload.monto
    cronograma: list[CronogramaItem] = []

    for numero in range(1, payload.plazo_meses + 1):
        interes = saldo * tem
        capital = cuota - interes

        if numero == payload.plazo_meses:
            capital = saldo
            cuota_final = capital + interes
            saldo = 0
        else:
            cuota_final = cuota
            saldo -= capital

        cronograma.append(
            CronogramaItem(
                numero_cuota=numero,
                capital=_money(capital),
                interes=_money(interes),
                cuota=_money(cuota_final),
                saldo=_money(max(saldo, 0)),
            )
        )

    total_pagar = sum(item.cuota for item in cronograma)
    return SimulacionCreditoResponse(
        monto=_money(payload.monto),
        plazo_meses=payload.plazo_meses,
        tea=round(payload.tea, 6),
        tem=round(tem, 8),
        cuota=_money(cuota),
        total_intereses=_money(total_pagar - payload.monto),
        total_pagar=_money(total_pagar),
        cronograma=cronograma,
    )
