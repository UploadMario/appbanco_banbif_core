from __future__ import annotations

from datetime import date
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from sqlalchemy import text

from app.db.session import ClientesSessionLocal
from app.schemas.credito import SimulacionCreditoRequest
from app.services.credito_service import simular_credito


DOCUMENTO = "40118120"
EXPEDIENTE = "BBF-HOME-40118120"


def add_months(value: date, months: int) -> date:
    month = value.month - 1 + months
    year = value.year + month // 12
    month = month % 12 + 1
    day = min(value.day, 28)
    return date(year, month, day)


def main() -> None:
    with ClientesSessionLocal() as db:
        cliente = db.execute(
            text(
                """
                select c.id as cliente_id, u.id as usuario_id
                from clientes c
                join usuarios u on u.id = c.usuario_id
                where c.documento = :documento
                """
            ),
            {"documento": DOCUMENTO},
        ).mappings().first()
        if cliente is None:
            raise SystemExit("No existe el cliente demo 40118120. Ejecuta primero scripts/seed_30_casos_fast.py.")

        existing = db.execute(
            text("select id from creditos where cliente_id = :cliente_id limit 1"),
            {"cliente_id": cliente["cliente_id"]},
        ).mappings().first()
        if existing:
            print("Cliente demo ya tiene credito. No se hicieron cambios.")
            return

        producto = db.execute(
            text("select id from productos_credito where codigo = 'MICRO_CAPITAL' and activo = true limit 1")
        ).mappings().first()
        if producto is None:
            raise SystemExit("No existe producto MICRO_CAPITAL.")

        solicitud = db.execute(
            text(
                """
                insert into solicitudes_credito (
                  expediente, cliente_id, producto_id, canal, estado, monto, plazo_meses, tea,
                  destino, garantia, seguro_desgravamen, ingresos_mensuales, gastos_mensuales
                )
                values (
                  :expediente, :cliente_id, :producto_id, 'CLIENTE', 'DESEMBOLSADO',
                  8500, 12, 0.4092, 'Capital de trabajo', 'Inventario y equipos',
                  true, 5200, 2100
                )
                on conflict (expediente) do update set estado = excluded.estado, updated_at = now()
                returning *
                """
            ),
            {
                "expediente": EXPEDIENTE,
                "cliente_id": cliente["cliente_id"],
                "producto_id": producto["id"],
            },
        ).mappings().first()

        credito = db.execute(
            text(
                """
                insert into creditos (
                  solicitud_id, cliente_id, producto_id, monto_aprobado, saldo_pendiente,
                  plazo_meses, tea, estado, fecha_desembolso
                )
                values (
                  :solicitud_id, :cliente_id, :producto_id, 8500, 8500, 12, 0.4092,
                  'VIGENTE', current_date
                )
                returning *
                """
            ),
            {
                "solicitud_id": solicitud["id"],
                "cliente_id": cliente["cliente_id"],
                "producto_id": producto["id"],
            },
        ).mappings().first()

        simulacion = simular_credito(SimulacionCreditoRequest(monto=8500, plazo_meses=12, tea=0.4092))
        for item in simulacion.cronograma:
            db.execute(
                text(
                    """
                    insert into cronograma_credito (
                      credito_id, numero_cuota, fecha_vencimiento, capital, interes, cuota, saldo
                    )
                    values (
                      :credito_id, :numero_cuota, :fecha_vencimiento, :capital, :interes, :cuota, :saldo
                    )
                    on conflict (credito_id, numero_cuota) do nothing
                    """
                ),
                {
                    "credito_id": credito["id"],
                    "numero_cuota": item.numero_cuota,
                    "fecha_vencimiento": add_months(date.today(), item.numero_cuota),
                    "capital": item.capital,
                    "interes": item.interes,
                    "cuota": item.cuota,
                    "saldo": item.saldo,
                },
            )

        db.execute(
            text(
                """
                insert into movimientos (cliente_id, credito_id, tipo, descripcion, monto)
                values (:cliente_id, :credito_id, 'DESEMBOLSO', 'Desembolso credito empresarial demo', 8500)
                """
            ),
            {"cliente_id": cliente["cliente_id"], "credito_id": credito["id"]},
        )
        db.execute(
            text(
                """
                insert into notificaciones (cliente_id, titulo, mensaje)
                values (:cliente_id, 'Credito desembolsado', 'Tu credito empresarial demo ya esta disponible en la app.')
                """
            ),
            {"cliente_id": cliente["cliente_id"]},
        )
        db.execute(
            text(
                """
                insert into sync_outbox (tipo_evento, entidad, entidad_id, payload_json, estado)
                values (
                  'CREDITO_DESEMBOLSADO', 'creditos', cast(:credito_id as uuid),
                  jsonb_build_object(
                    'expediente', cast(:expediente as text),
                    'documento', cast(:documento as text)
                  ),
                  'PENDIENTE'
                )
                """
            ),
            {"credito_id": credito["id"], "expediente": EXPEDIENTE, "documento": DOCUMENTO},
        )
        db.commit()
        print("Cliente demo actualizado con credito, cronograma, movimiento y notificacion.")


if __name__ == "__main__":
    main()
