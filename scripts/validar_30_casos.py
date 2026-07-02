from __future__ import annotations

import sys
from pathlib import Path

from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.data.casos_credito_pdf import CASOS_CREDITO_EMPRESARIAL, CASOS_RESUMEN_ESPERADO
from app.db.session import VentasSessionLocal


def one(db, sql: str, params: dict | None = None):
    return db.execute(text(sql), params or {}).mappings().first()


def scalar(db, sql: str, params: dict | None = None):
    return db.execute(text(sql), params or {}).scalar()


def validate_case(db, caso: dict) -> list[str]:
    errors: list[str] = []
    solicitud = one(
        db,
        """
        select s.*, c.documento, c.negocio_nombre
        from solicitudes_credito s
        join clientes c on c.id = s.cliente_id
        where s.caso_numero = :caso
        """,
        {"caso": caso["case_number"]},
    )
    if solicitud is None:
        return ["No existe solicitud"]
    if solicitud["documento"] != caso["documento"]:
        errors.append("Documento no coincide")
    if float(solicitud["monto"]) != float(caso["monto_solicitado"]):
        errors.append("Monto solicitado no coincide")
    if int(solicitud["plazo_meses"]) != int(caso["plazo_meses"]):
        errors.append("Plazo no coincide")
    if solicitud["decision_comite"] != caso["decision"]:
        errors.append(f"Decision esperada {caso['decision']} pero fue {solicitud['decision_comite']}")

    negocio = scalar(db, "select count(*) from negocios where cliente_id = :id", {"id": solicitud["cliente_id"]})
    asesor = solicitud["asesor_id"]
    visita = scalar(
        db,
        """
        select count(*)
        from visitas_cliente v
        join cartera_diaria cd on cd.id = v.cartera_id
        where cd.cliente_id = :cliente_id
        """,
        {"cliente_id": solicitud["cliente_id"]},
    )
    evaluacion = one(db, "select * from evaluaciones_credito where solicitud_id = :id limit 1", {"id": solicitud["id"]})
    buro = one(db, "select * from buro_consultas where solicitud_id = :id limit 1", {"id": solicitud["id"]})
    documentos = scalar(db, "select count(*) from documentos_solicitud where solicitud_id = :id", {"id": solicitud["id"]})
    firma = scalar(db, "select count(*) from firmas_solicitud where solicitud_id = :id", {"id": solicitud["id"]})

    if not negocio:
        errors.append("No tiene negocio")
    if asesor is None:
        errors.append("No tiene asesor asignado")
    if not visita:
        errors.append("No tiene visita")
    if evaluacion is None:
        errors.append("No tiene pre-evaluacion")
    elif evaluacion["resultado"] != caso["pre_evaluacion"]:
        errors.append(f"Pre-evaluacion esperada {caso['pre_evaluacion']} pero fue {evaluacion['resultado']}")
    if buro is None:
        errors.append("No tiene buro")
    else:
        if buro["calificacion"] != caso["buro"]:
            errors.append(f"Buro esperado {caso['buro']} pero fue {buro['calificacion']}")
        if bool(buro["en_lista_negra"]) != bool(caso["inhabilitado"]):
            errors.append("Indicador de inhabilitados no coincide")
    if documentos < 5:
        errors.append("Documentos incompletos")
    if not firma:
        errors.append("Firma no registrada")

    credito = one(db, "select * from creditos where solicitud_id = :id", {"id": solicitud["id"]})
    if caso["decision"] == "RECHAZADO":
        if solicitud["estado"] != "RECHAZADO":
            errors.append("Rechazado no quedo en estado RECHAZADO")
        if credito is not None:
            errors.append("Rechazado no debe tener credito")
    else:
        if solicitud["estado"] != "DESEMBOLSADO":
            errors.append("Aprobado/condicionado no quedo DESEMBOLSADO")
        if credito is None:
            errors.append("No tiene credito desembolsado")
        else:
            if round(float(credito["monto_aprobado"]), 2) != round(float(caso["monto_aprobado"]), 2):
                errors.append("Monto aprobado no coincide")
            cuotas = scalar(db, "select count(*) from cronograma_credito where credito_id = :id", {"id": credito["id"]})
            saldo_final = scalar(
                db,
                """
                select saldo from cronograma_credito
                where credito_id = :id
                order by numero_cuota desc
                limit 1
                """,
                {"id": credito["id"]},
            )
            if cuotas != caso["plazo_meses"]:
                errors.append(f"Cronograma tiene {cuotas} cuotas y se esperaban {caso['plazo_meses']}")
            if round(float(saldo_final or 0), 2) != 0:
                errors.append("Saldo final no cierra en 0.00")
    return errors


def main() -> int:
    if VentasSessionLocal is None:
        print("ERROR: VENTAS_DATABASE_URL no esta configurada.")
        return 2
    with VentasSessionLocal() as db:
        total = scalar(db, "select count(*) from solicitudes_credito where caso_numero is not null")
        if total != 30:
            print(f"ERROR: existen {total} casos, se esperaban 30. Ejecuta scripts\\seed_30_casos.py.")
            return 1
        failed = 0
        for caso in CASOS_CREDITO_EMPRESARIAL:
            errors = validate_case(db, caso)
            if errors:
                failed += 1
                print(f"ERROR Caso {caso['case_number']}: {'; '.join(errors)}")
            else:
                print(f"OK Caso {caso['case_number']}")
        resumen = one(
            db,
            """
            select
              count(*) filter (where decision_comite = 'APROBADO') as desembolsados,
              count(*) filter (where estado = 'DESEMBOLSADO') as desembolsados_finales,
              count(*) filter (where decision_comite = 'CONDICIONADO') as condicionados,
              count(*) filter (where estado = 'RECHAZADO') as rechazados
            from solicitudes_credito
            where caso_numero is not null
            """,
        )
        print(
            "Resumen:",
            f"desembolsados_aprobados={resumen['desembolsados']}",
            f"condicionados={resumen['condicionados']}",
            f"rechazados={resumen['rechazados']}",
            f"desembolsos_finales={resumen['desembolsados_finales']}",
        )
        if resumen["desembolsados"] != CASOS_RESUMEN_ESPERADO["desembolsados"]:
            failed += 1
        if resumen["condicionados"] != CASOS_RESUMEN_ESPERADO["condicionados"]:
            failed += 1
        if resumen["rechazados"] != CASOS_RESUMEN_ESPERADO["rechazados"]:
            failed += 1
        return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
