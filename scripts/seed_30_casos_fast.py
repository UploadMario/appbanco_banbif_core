from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

from dateutil.relativedelta import relativedelta
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.data.casos_credito_pdf import CASOS_CREDITO_EMPRESARIAL
from app.db.session import ClientesSessionLocal, VentasSessionLocal
from app.schemas.credito import SimulacionCreditoRequest
from app.services.credito_service import simular_credito
from scripts.seed_30_casos import ensure_catalog, ensure_schema


DOCS = ["DNI_ANVERSO", "DNI_REVERSO", "SUSTENTO_NEGOCIO", "FOTO_NEGOCIO", "FOTO_VISITA"]
EVENTS = [
    "SOLICITUD_CREADA",
    "SOLICITUD_ASIGNADA",
    "VISITA_REGISTRADA",
    "PRE_EVALUACION_REALIZADA",
    "BURO_CONSULTADO",
    "DOCUMENTOS_ADJUNTADOS",
    "FIRMA_CAPTURADA",
    "EXPEDIENTE_ENVIADO_COMITE",
    "COMITE_DECIDIDO",
    "CREDITO_DESEMBOLSADO",
    "CRONOGRAMA_GENERADO",
    "SOLICITUD_RECHAZADA",
]


def sid(kind: str, case_number: int, suffix: str = "") -> str:
    return str(uuid5(NAMESPACE_URL, f"banbif:credito-empresarial:{kind}:{case_number}:{suffix}"))


def cliente_password(documento: str) -> str:
    return f"Cliente#{documento[-4:]}Demo"


def q(db, sql: str, params=None):
    return db.execute(text(sql), params or {})


def execmany(db, sql: str, rows: list[dict]) -> None:
    if rows:
        db.execute(text(sql), rows)


def asesor_for_case(asesores: dict[str, str], case_number: int) -> str:
    if case_number <= 10:
        return asesores["ASESOR001"]
    if case_number <= 20:
        return asesores["ASESOR002"]
    return asesores["ASESOR003"]


def build_rows(asesores: dict[str, str], producto_id: str) -> dict[str, list[dict]]:
    rows: dict[str, list[dict]] = {
        "usuarios": [],
        "clientes": [],
        "negocios": [],
        "solicitudes": [],
        "cartera": [],
        "visitas": [],
        "evaluaciones": [],
        "buro": [],
        "documentos": [],
        "firmas": [],
        "comite": [],
        "creditos": [],
        "cronograma": [],
        "desembolsos": [],
        "movimientos": [],
        "notificaciones": [],
        "outbox": [],
        "casos": [],
    }
    for c in CASOS_CREDITO_EMPRESARIAL:
        n = c["case_number"]
        asesor_id = asesor_for_case(asesores, n)
        usuario_id = sid("usuario", n)
        cliente_id = sid("cliente", n)
        negocio_id = sid("negocio", n)
        solicitud_id = sid("solicitud", n)
        cartera_id = sid("cartera", n)
        credito_id = sid("credito", n)
        expediente = f"BANBIF-EMP-{n:02d}"
        desembolsado = c["decision"] in {"APROBADO", "CONDICIONADO"}
        estado = "DESEMBOLSADO" if desembolsado else "RECHAZADO"
        monto_aprobado = c["monto_aprobado"] if desembolsado else None
        fecha_desembolso = datetime.strptime(c["fecha_desembolso"], "%d/%m/%Y").date() if c["fecha_desembolso"] else None
        capacidad = c["ingreso_mensual"] - c["gasto_mensual"]
        ratio = c["cuota_referencia"] / capacidad if capacidad > 0 else 999

        rows["usuarios"].append(
            {
                "id": usuario_id,
                "documento": c["documento"],
                "email": f"cli.{c['documento']}@bancoandino-demo.local",
                "nombre": c["name"],
                "password": cliente_password(c["documento"]),
            }
        )
        rows["clientes"].append(
            {
                "id": cliente_id,
                "usuario_id": usuario_id,
                "documento": c["documento"],
                "telefono": c["telefono"],
                "correo": f"cli.{c['documento']}@bancoandino-demo.local",
                "direccion": c["distrito"],
                "negocio": c["negocio"],
            }
        )
        rows["negocios"].append(
            {
                "id": negocio_id,
                "cliente_id": cliente_id,
                "nombre": c["negocio"],
                "rubro": c["rubro"],
                "distrito": c["distrito"],
                "antiguedad": c["antiguedad_meses"],
                "ingreso": c["ingreso_mensual"],
                "gasto": c["gasto_mensual"],
            }
        )
        rows["solicitudes"].append(
            {
                "id": solicitud_id,
                "expediente": expediente,
                "caso": n,
                "cliente_id": cliente_id,
                "asesor_id": asesor_id,
                "producto_id": producto_id,
                "negocio_id": negocio_id,
                "estado": estado,
                "monto": c["monto_solicitado"],
                "plazo": c["plazo_meses"],
                "tea": c["tea"],
                "destino": c["destino"],
                "garantia": c["garantia"],
                "seguro": c["seguro_desgravamen"],
                "ingresos": c["ingreso_mensual"],
                "gastos": c["gasto_mensual"],
                "cuota_ref": c["cuota_referencia"],
                "monto_aprobado": monto_aprobado,
                "decision": c["decision"],
                "motivo_rechazo": c["motivo"] if c["decision"] == "RECHAZADO" else None,
                "condicion": c["motivo"] if c["decision"] == "CONDICIONADO" else None,
                "fecha_desembolso": fecha_desembolso,
                "dia_pago": c["dia_pago"],
                "cuota_final": c["cuota_mensual_final"],
            }
        )
        rows["cartera"].append(
            {
                "id": cartera_id,
                "asesor_id": asesor_id,
                "cliente_id": cliente_id,
                "tipo": c["tipo_gestion"],
                "prioridad": {"alta": 1, "media": 2, "normal": 3}.get(c["prioridad"], 3),
                "orden": n,
            }
        )
        rows["visitas"].append(
            {
                "id": sid("visita", n),
                "cartera_id": cartera_id,
                "asesor_id": asesor_id,
                "resultado": c["resultado_visita"],
                "observacion": f"Visita caso {n} segun PDF.",
                "latitud": c["latitud"],
                "longitud": c["longitud"],
            }
        )
        rows["evaluaciones"].append(
            {
                "id": sid("evaluacion", n),
                "solicitud_id": solicitud_id,
                "capacidad": capacidad,
                "ingresos": c["ingreso_mensual"],
                "gastos": c["gasto_mensual"],
                "cuota": c["cuota_referencia"],
                "ratio": ratio,
                "puntaje": c["puntaje"],
                "resultado": c["pre_evaluacion"],
            }
        )
        rows["buro"].append(
            {
                "id": sid("buro", n),
                "solicitud_id": solicitud_id,
                "calificacion": c["buro"],
                "entidades": c["entidades_deuda"],
                "deuda": c["deuda_total"],
                "mora": c["dias_mora"],
                "lista": c["inhabilitado"],
                "resultado": "NO_APTO" if c["inhabilitado"] or c["buro"] in {"DUDOSO", "PERDIDA"} else "OBSERVADO" if c["buro"] != "NORMAL" else "APTO",
            }
        )
        for doc in DOCS:
            rows["documentos"].append(
                {
                    "id": sid("documento", n, doc),
                    "solicitud_id": solicitud_id,
                    "tipo": doc,
                    "storage_path": f"placeholder/caso_{n:02d}/{doc.lower()}.jpg",
                    "metadata": json.dumps({"placeholder": True, "caso": n}),
                }
            )
        rows["firmas"].append({"id": sid("firma", n), "solicitud_id": solicitud_id, "storage_path": f"placeholder/caso_{n:02d}/firma.png"})
        rows["comite"].append(
            {
                "id": sid("comite", n),
                "solicitud_id": solicitud_id,
                "decision": c["decision"],
                "motivo": c["motivo"],
                "monto_aprobado": monto_aprobado,
            }
        )
        rows["casos"].append(
            {
                "caso": n,
                "documento": c["documento"],
                "nombre": c["name"],
                "payload": json.dumps(c),
                "decision": c["decision"],
                "monto": c["monto_solicitado"],
                "monto_aprobado": monto_aprobado,
                "cuota": c["cuota_mensual_final"],
            }
        )
        for event in EVENTS:
            if event == "SOLICITUD_RECHAZADA" and desembolsado:
                continue
            if event in {"CREDITO_DESEMBOLSADO", "CRONOGRAMA_GENERADO"} and not desembolsado:
                continue
            rows["outbox"].append(
                {
                    "id": sid("outbox", n, event),
                    "evento": event,
                    "entidad": "creditos" if event in {"CREDITO_DESEMBOLSADO", "CRONOGRAMA_GENERADO"} else "solicitudes_credito",
                    "entidad_id": credito_id if event in {"CREDITO_DESEMBOLSADO", "CRONOGRAMA_GENERADO"} else solicitud_id,
                    "payload": json.dumps({"caso": n, "expediente": expediente, "decision": c["decision"]}),
                }
            )
        if not desembolsado:
            continue
        rows["creditos"].append(
            {
                "id": credito_id,
                "solicitud_id": solicitud_id,
                "cliente_id": cliente_id,
                "producto_id": producto_id,
                "monto": monto_aprobado,
                "plazo": c["plazo_meses"],
                "tea": c["tea"],
                "fecha": fecha_desembolso,
            }
        )
        rows["desembolsos"].append(
            {
                "id": sid("desembolso", n),
                "solicitud_id": solicitud_id,
                "credito_id": credito_id,
                "monto": monto_aprobado,
                "fecha": fecha_desembolso,
                "dia": c["dia_pago"],
            }
        )
        rows["movimientos"].append(
            {
                "id": sid("movimiento", n),
                "cliente_id": cliente_id,
                "credito_id": credito_id,
                "descripcion": f"Desembolso caso {n} BanBif",
                "monto": monto_aprobado,
            }
        )
        rows["notificaciones"].append(
            {
                "id": sid("notificacion", n),
                "cliente_id": cliente_id,
                "mensaje": f"Expediente {expediente} desembolsado por S/ {monto_aprobado:.2f}.",
            }
        )
        sim = simular_credito(SimulacionCreditoRequest(monto=monto_aprobado, plazo_meses=c["plazo_meses"], tea=c["tea"]))
        for item in sim.cronograma:
            fecha_pago = (fecha_desembolso + relativedelta(months=item.numero_cuota)).replace(day=min(c["dia_pago"], 28))
            rows["cronograma"].append(
                {
                    "id": sid("cronograma", n, str(item.numero_cuota)),
                    "credito_id": credito_id,
                    "numero": item.numero_cuota,
                    "fecha": fecha_pago,
                    "capital": item.capital,
                    "interes": item.interes,
                    "cuota": item.cuota,
                    "saldo": item.saldo,
                }
            )
    return rows


def seed(db, label: str) -> None:
    ensure_schema(db)
    _asesor_id, producto_id = ensure_catalog(db)
    asesores = {
        row["codigo_asesor"]: str(row["id"])
        for row in q(
            db,
            """
            select id, codigo_asesor
            from asesores
            where codigo_asesor in ('ASESOR001', 'ASESOR002', 'ASESOR003')
            """,
        ).mappings()
    }
    if set(asesores) != {"ASESOR001", "ASESOR002", "ASESOR003"}:
        raise RuntimeError("No se pudieron preparar los asesores demo ASESOR001, ASESOR002 y ASESOR003.")
    rows = build_rows(asesores, str(producto_id))
    execmany(db, """
        insert into usuarios (id, rol_id, documento, email, nombre, password_hash)
        values (cast(:id as uuid), (select id from roles where codigo = 'CLIENTE'), :documento, :email, :nombre, crypt(:password, gen_salt('bf')))
        on conflict (documento) do update set nombre = excluded.nombre, email = excluded.email, password_hash = excluded.password_hash, failed_login_attempts = 0, locked_until = null, activo = true
    """, rows["usuarios"])
    execmany(db, """
        insert into clientes (id, usuario_id, documento, telefono, correo, direccion, negocio_nombre)
        values (cast(:id as uuid), cast(:usuario_id as uuid), :documento, :telefono, :correo, :direccion, :negocio)
        on conflict (documento) do update set telefono = excluded.telefono, correo = excluded.correo, direccion = excluded.direccion, negocio_nombre = excluded.negocio_nombre
    """, rows["clientes"])
    execmany(db, """
        insert into negocios (id, cliente_id, nombre, rubro, distrito, antiguedad_meses, ingreso_mensual, gasto_mensual)
        values (cast(:id as uuid), cast(:cliente_id as uuid), :nombre, :rubro, :distrito, :antiguedad, :ingreso, :gasto)
        on conflict (cliente_id, nombre) do update set rubro = excluded.rubro, distrito = excluded.distrito, antiguedad_meses = excluded.antiguedad_meses, ingreso_mensual = excluded.ingreso_mensual, gasto_mensual = excluded.gasto_mensual
    """, rows["negocios"])
    execmany(db, """
        insert into solicitudes_credito (
          id, expediente, caso_numero, cliente_id, asesor_id, producto_id, negocio_id, canal, estado,
          monto, plazo_meses, tea, destino, garantia, seguro_desgravamen, ingresos_mensuales, gastos_mensuales,
          cuota_referencia, monto_aprobado, decision_comite, motivo_rechazo, condicion, fecha_desembolso, dia_pago, cuota_mensual_final
        )
        values (
          cast(:id as uuid), :expediente, :caso, cast(:cliente_id as uuid), cast(:asesor_id as uuid), cast(:producto_id as uuid), cast(:negocio_id as uuid), 'CLIENTE', :estado,
          :monto, :plazo, :tea, :destino, :garantia, :seguro, :ingresos, :gastos,
          :cuota_ref, :monto_aprobado, :decision, :motivo_rechazo, :condicion, :fecha_desembolso, :dia_pago, :cuota_final
        )
        on conflict (expediente) do update set asesor_id = excluded.asesor_id, estado = excluded.estado, monto_aprobado = excluded.monto_aprobado, decision_comite = excluded.decision_comite, motivo_rechazo = excluded.motivo_rechazo, condicion = excluded.condicion, fecha_desembolso = excluded.fecha_desembolso, dia_pago = excluded.dia_pago, cuota_mensual_final = excluded.cuota_mensual_final
    """, rows["solicitudes"])
    execmany(db, """
        insert into cartera_diaria (id, asesor_id, cliente_id, tipo, prioridad, estado, orden_visita)
        values (cast(:id as uuid), cast(:asesor_id as uuid), cast(:cliente_id as uuid), :tipo, :prioridad, 'GESTIONADO', :orden)
        on conflict (id) do update set asesor_id = excluded.asesor_id, cliente_id = excluded.cliente_id, estado = excluded.estado, prioridad = excluded.prioridad, orden_visita = excluded.orden_visita
    """, rows["cartera"])
    execmany(db, """
        insert into visitas_cliente (id, cartera_id, asesor_id, resultado, observacion, latitud, longitud)
        values (cast(:id as uuid), cast(:cartera_id as uuid), cast(:asesor_id as uuid), :resultado, :observacion, :latitud, :longitud)
        on conflict (id) do nothing
    """, rows["visitas"])
    execmany(db, """
        insert into evaluaciones_credito (id, solicitud_id, capacidad_pago, ingresos_mensuales, gastos_mensuales, cuota_estimada, ratio_cuota_capacidad, puntaje, resultado, observacion)
        values (cast(:id as uuid), cast(:solicitud_id as uuid), :capacidad, :ingresos, :gastos, :cuota, :ratio, :puntaje, :resultado, 'Pre-evaluacion esperada por PDF')
        on conflict (id) do nothing
    """, rows["evaluaciones"])
    execmany(db, """
        insert into buro_consultas (id, solicitud_id, calificacion, entidades_deuda, deuda_total, dias_mora, en_lista_negra, resultado)
        values (cast(:id as uuid), cast(:solicitud_id as uuid), :calificacion, :entidades, :deuda, :mora, :lista, :resultado)
        on conflict (id) do nothing
    """, rows["buro"])
    execmany(db, """
        insert into documentos_solicitud (id, solicitud_id, tipo, storage_path, metadata_json, validado)
        values (cast(:id as uuid), cast(:solicitud_id as uuid), :tipo, :storage_path, cast(:metadata as jsonb), true)
        on conflict (id) do nothing
    """, rows["documentos"])
    execmany(db, """
        insert into firmas_solicitud (id, solicitud_id, storage_path, consentimiento)
        values (cast(:id as uuid), cast(:solicitud_id as uuid), :storage_path, true)
        on conflict (id) do nothing
    """, rows["firmas"])
    execmany(db, """
        insert into comite_decisiones (id, solicitud_id, decision, motivo, monto_aprobado)
        values (cast(:id as uuid), cast(:solicitud_id as uuid), :decision, :motivo, :monto_aprobado)
        on conflict (id) do nothing
    """, rows["comite"])
    execmany(db, """
        insert into creditos (id, solicitud_id, cliente_id, producto_id, monto_aprobado, saldo_pendiente, plazo_meses, tea, fecha_desembolso)
        values (cast(:id as uuid), cast(:solicitud_id as uuid), cast(:cliente_id as uuid), cast(:producto_id as uuid), :monto, :monto, :plazo, :tea, :fecha)
        on conflict (solicitud_id) do update set monto_aprobado = excluded.monto_aprobado, saldo_pendiente = excluded.saldo_pendiente, fecha_desembolso = excluded.fecha_desembolso
    """, rows["creditos"])
    execmany(db, """
        insert into cronograma_credito (id, credito_id, numero_cuota, fecha_vencimiento, capital, interes, cuota, saldo)
        values (cast(:id as uuid), cast(:credito_id as uuid), :numero, :fecha, :capital, :interes, :cuota, :saldo)
        on conflict (credito_id, numero_cuota) do update set fecha_vencimiento = excluded.fecha_vencimiento, capital = excluded.capital, interes = excluded.interes, cuota = excluded.cuota, saldo = excluded.saldo
    """, rows["cronograma"])
    execmany(db, """
        insert into desembolsos (id, solicitud_id, credito_id, monto, fecha_desembolso, dia_pago)
        values (cast(:id as uuid), cast(:solicitud_id as uuid), cast(:credito_id as uuid), :monto, :fecha, :dia)
        on conflict (solicitud_id) do update set monto = excluded.monto, fecha_desembolso = excluded.fecha_desembolso, dia_pago = excluded.dia_pago
    """, rows["desembolsos"])
    execmany(db, """
        insert into movimientos (id, cliente_id, credito_id, tipo, descripcion, monto)
        values (cast(:id as uuid), cast(:cliente_id as uuid), cast(:credito_id as uuid), 'DESEMBOLSO', :descripcion, :monto)
        on conflict (id) do nothing
    """, rows["movimientos"])
    execmany(db, """
        insert into notificaciones (id, cliente_id, titulo, mensaje)
        values (cast(:id as uuid), cast(:cliente_id as uuid), 'Credito desembolsado', :mensaje)
        on conflict (id) do nothing
    """, rows["notificaciones"])
    execmany(db, """
        insert into sync_outbox (id, tipo_evento, entidad, entidad_id, payload_json, estado)
        values (cast(:id as uuid), :evento, :entidad, cast(:entidad_id as uuid), cast(:payload as jsonb), 'PROCESADO')
        on conflict (id) do nothing
    """, rows["outbox"])
    execmany(db, """
        insert into credito_casos_demo (caso_numero, documento, cliente_nombre, payload_json, decision_esperada, monto_solicitado, monto_aprobado, cuota_mensual_final)
        values (:caso, :documento, :nombre, cast(:payload as jsonb), :decision, :monto, :monto_aprobado, :cuota)
        on conflict (caso_numero) do update set payload_json = excluded.payload_json, decision_esperada = excluded.decision_esperada, monto_aprobado = excluded.monto_aprobado, cuota_mensual_final = excluded.cuota_mensual_final, updated_at = now()
    """, rows["casos"])
    q(db, "insert into cr_clientes select * from clientes on conflict do nothing")
    q(db, "insert into cr_creditos select * from creditos on conflict do nothing")
    q(db, "insert into cr_cronograma select * from cronograma_credito on conflict do nothing")
    q(db, "insert into cr_movimientos select * from movimientos on conflict do nothing")
    db.commit()
    print(f"OK {label}: 30 casos cargados")


def main() -> None:
    if ClientesSessionLocal is None or VentasSessionLocal is None:
        raise SystemExit("CLIENTES_DATABASE_URL y VENTAS_DATABASE_URL deben estar configuradas.")
    with ClientesSessionLocal() as db:
        seed(db, "CLIENTES")
    with VentasSessionLocal() as db:
        seed(db, "VENTAS")


if __name__ == "__main__":
    main()
