from __future__ import annotations

import json
import sys
from datetime import datetime
from pathlib import Path

from dateutil.relativedelta import relativedelta
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.data.casos_credito_pdf import CASOS_CREDITO_EMPRESARIAL
from app.db.session import ClientesSessionLocal, VentasSessionLocal
from app.schemas.credito import SimulacionCreditoRequest
from app.services.credito_service import simular_credito


EVENTOS_FLUJO = [
    "SOLICITUD_CREADA",
    "SOLICITUD_ASIGNADA",
    "VISITA_REGISTRADA",
    "PRE_EVALUACION_REALIZADA",
    "BURO_CONSULTADO",
    "DOCUMENTOS_ADJUNTADOS",
    "FIRMA_CAPTURADA",
    "EXPEDIENTE_ENVIADO_COMITE",
    "COMITE_DECIDIDO",
]

DOCUMENTOS_REQUERIDOS = [
    "DNI_ANVERSO",
    "DNI_REVERSO",
    "SUSTENTO_NEGOCIO",
    "FOTO_NEGOCIO",
    "FOTO_VISITA",
]


def cliente_password(documento: str) -> str:
    return f"Cliente#{documento[-4:]}Demo"


def q(db, sql: str, params: dict | None = None):
    return db.execute(text(sql), params or {})


def ensure_schema(db) -> None:
    q(db, 'create extension if not exists "pgcrypto"')
    q(
        db,
        """
        create table if not exists negocios (
          id uuid primary key default gen_random_uuid(),
          cliente_id uuid not null references clientes(id),
          nombre varchar(160) not null,
          rubro varchar(120),
          distrito varchar(120),
          antiguedad_meses int not null default 0,
          ingreso_mensual numeric(14,2) not null default 0,
          gasto_mensual numeric(14,2) not null default 0,
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now(),
          unique (cliente_id, nombre)
        )
        """,
    )
    q(
        db,
        """
        alter table solicitudes_credito add column if not exists caso_numero int unique;
        alter table solicitudes_credito add column if not exists negocio_id uuid references negocios(id);
        alter table solicitudes_credito add column if not exists ingresos_mensuales numeric(14,2);
        alter table solicitudes_credito add column if not exists gastos_mensuales numeric(14,2);
        alter table solicitudes_credito add column if not exists cuota_referencia numeric(14,2);
        alter table solicitudes_credito add column if not exists monto_aprobado numeric(14,2);
        alter table solicitudes_credito add column if not exists decision_comite varchar(30);
        alter table solicitudes_credito add column if not exists fecha_desembolso date;
        alter table solicitudes_credito add column if not exists dia_pago int;
        alter table solicitudes_credito add column if not exists cuota_mensual_final numeric(14,2);
        alter table evaluaciones_credito add column if not exists ingresos_mensuales numeric(14,2) not null default 0;
        alter table evaluaciones_credito add column if not exists gastos_mensuales numeric(14,2) not null default 0;
        alter table evaluaciones_credito add column if not exists cuota_estimada numeric(14,2) not null default 0;
        alter table evaluaciones_credito add column if not exists ratio_cuota_capacidad numeric(10,4) not null default 0;
        alter table evaluaciones_credito add column if not exists puntaje int not null default 0;
        alter table buro_consultas add column if not exists entidades_deuda int not null default 0;
        alter table buro_consultas add column if not exists deuda_total numeric(14,2) not null default 0;
        alter table buro_consultas add column if not exists dias_mora int not null default 0;
        alter table productos_credito add column if not exists updated_at timestamptz;
        """,
    )
    q(
        db,
        """
        do $$
        begin
          if exists (
            select 1 from pg_constraint c
            join pg_class t on t.oid = c.conrelid
            where t.relname = 'evaluaciones_credito'
              and c.conname = 'evaluaciones_credito_resultado_check'
          ) then
            alter table evaluaciones_credito drop constraint evaluaciones_credito_resultado_check;
          end if;
          alter table evaluaciones_credito
            add constraint evaluaciones_credito_resultado_check
            check (resultado in ('APTO','REVISAR','NO_PROCEDE','OBSERVADO','NO_APTO'));
        exception
          when duplicate_object then null;
        end $$;
        """,
    )
    q(
        db,
        """
        create table if not exists comite_decisiones (
          id uuid primary key default gen_random_uuid(),
          solicitud_id uuid not null references solicitudes_credito(id),
          usuario_id uuid references usuarios(id),
          decision varchar(30) not null,
          motivo text,
          monto_aprobado numeric(14,2),
          created_at timestamptz not null default now()
        );
        create table if not exists desembolsos (
          id uuid primary key default gen_random_uuid(),
          solicitud_id uuid not null unique references solicitudes_credito(id),
          credito_id uuid references creditos(id),
          monto numeric(14,2) not null,
          fecha_desembolso date not null,
          dia_pago int not null,
          created_at timestamptz not null default now()
        );
        create table if not exists credito_casos_demo (
          caso_numero int primary key,
          documento varchar(20) not null,
          cliente_nombre varchar(120) not null,
          payload_json jsonb not null,
          decision_esperada varchar(30) not null,
          monto_solicitado numeric(14,2) not null,
          monto_aprobado numeric(14,2),
          cuota_mensual_final numeric(14,2),
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now()
        )
        """,
    )
    q(
        db,
        """
        create table if not exists producto_financiero_config (
          codigo varchar(40) primary key,
          nombre varchar(160) not null,
          tcea_min_referencial numeric(10,6),
          tea_referencial numeric(10,6),
          seguro_desgravamen numeric(10,6) not null default 0,
          itf numeric(10,6) not null default 0,
          gastos_operativos numeric(14,2) not null default 0,
          monto_min numeric(14,2) not null default 0,
          monto_max numeric(14,2) not null default 0,
          plazo_min_meses int not null default 1,
          plazo_max_meses int not null default 60,
          advertencia text not null,
          fuente varchar(240),
          activo boolean not null default true,
          created_at timestamptz not null default now(),
          updated_at timestamptz not null default now()
        );
        create table if not exists auditoria_financiera (
          id uuid primary key default gen_random_uuid(),
          usuario_id uuid references usuarios(id),
          accion varchar(80) not null,
          entidad varchar(80) not null,
          entidad_id varchar(80) not null,
          motivo text not null,
          cambios_json jsonb not null,
          created_at timestamptz not null default now()
        )
        """,
    )
    db.commit()


def ensure_catalog(db) -> tuple[str, str]:
    q(
        db,
        """
        insert into roles (codigo, nombre) values
          ('CLIENTE', 'Cliente'),
          ('ASESOR', 'Asesor de negocios'),
          ('SUPERVISOR', 'Supervisor'),
          ('ADMIN', 'Administrador'),
          ('SUPERADMIN', 'Superadministrador'),
          ('AUDITOR', 'Auditor QA')
        on conflict (codigo) do nothing
        """,
    )
    agencia_id = q(
        db,
        """
        insert into agencias (nombre, distrito)
        values ('Agencia Huancayo', 'Huancayo')
        on conflict do nothing
        returning id
        """,
    ).scalar()
    if agencia_id is None:
        agencia_id = q(db, "select id from agencias where nombre = 'Agencia Huancayo' limit 1").scalar()
    q(
        db,
        """
        insert into productos_credito (
          codigo, nombre, tea_min, tea_max, monto_min, monto_max, plazo_min_meses, plazo_max_meses
        ) values (
          'MICRO_CAPITAL', 'Credito Empresarial - Microempresa', 0.409200, 0.439200, 1000, 50000, 3, 36
        )
        on conflict (codigo) do update set
          nombre = excluded.nombre,
          tea_min = excluded.tea_min,
          tea_max = excluded.tea_max,
          monto_min = excluded.monto_min,
          monto_max = excluded.monto_max,
          plazo_min_meses = excluded.plazo_min_meses,
          plazo_max_meses = excluded.plazo_max_meses
        """,
    )
    q(
        db,
        """
        insert into productos_credito (
          codigo, nombre, tea_min, tea_max, monto_min, monto_max, plazo_min_meses, plazo_max_meses
        ) values (
          'PRESTAMO_PERSONAL', 'Prestamo Personal BanBif', 0.213600, 1.000000, 1000, 80000, 6, 60
        )
        on conflict (codigo) do update set
          nombre = excluded.nombre,
          monto_min = excluded.monto_min,
          monto_max = excluded.monto_max,
          plazo_min_meses = excluded.plazo_min_meses,
          plazo_max_meses = excluded.plazo_max_meses
        """,
    )
    q(
        db,
        """
        insert into producto_financiero_config (
          codigo, nombre, tcea_min_referencial, tea_referencial, seguro_desgravamen, itf,
          gastos_operativos, monto_min, monto_max, plazo_min_meses, plazo_max_meses,
          advertencia, fuente
        ) values (
          'PRESTAMO_PERSONAL',
          'Prestamo Personal BanBif',
          0.213600,
          null,
          0,
          0,
          0,
          1000,
          80000,
          6,
          60,
          'La simulación es referencial. La tasa final, cuota y condiciones están sujetas a evaluación crediticia, perfil del cliente, monto solicitado, plazo elegido y políticas vigentes del banco.',
          'BanBif Prestamos Personales - TCEA desde 21.36% anual referencial'
        )
        on conflict (codigo) do nothing
        """,
    )
    internal_users = [
        ("ASESOR", "ASESOR001", "asesor001@bancoandino-demo.local", "Asesor Principal Banco Andino", "Asesor#2026Demo"),
        ("ASESOR", "ASESOR002", "asesor002@bancoandino-demo.local", "Asesor Secundario Banco Andino", "Asesor#2026Demo"),
        ("ASESOR", "ASESOR003", "asesor003@bancoandino-demo.local", "Asesor Tercero Banco Andino", "Asesor#2026Demo"),
        ("SUPERVISOR", "SUP001", "supervisor001@bancoandino-demo.local", "Supervisor de Creditos Banco Andino", "Supervisor#2026Demo"),
        ("ADMIN", "ADM001", "admin.core@bancoandino-demo.local", "Administrador Core Banco Andino", "AdminCore#2026Demo"),
        ("SUPERADMIN", "ROOT001", "root.demo@bancoandino-demo.local", "Superadministrador Demo Banco Andino", "Root#2026Demo"),
        ("AUDITOR", "QA001", "qa.demo@bancoandino-demo.local", "Auditor QA Demo Banco Andino", "Qa#2026Demo"),
    ]
    for role_code, code, email, name, password in internal_users:
        q(
            db,
            """
            insert into usuarios (rol_id, codigo_empleado, email, nombre, password_hash, activo)
            values (
              (select id from roles where codigo = :role_code),
              :code,
              :email,
              :name,
              crypt(:password, gen_salt('bf')),
              true
            )
            on conflict (codigo_empleado) do update set
              rol_id = excluded.rol_id,
              email = excluded.email,
              nombre = excluded.nombre,
              password_hash = excluded.password_hash,
              activo = true,
              failed_login_attempts = 0,
              locked_until = null,
              updated_at = now()
            """,
            {"role_code": role_code, "code": code, "email": email, "name": name, "password": password},
        )
    asesor_user_id = q(
        db,
        "select id from usuarios where codigo_empleado = 'ASESOR001'",
    ).scalar()
    asesor_id = q(
        db,
        """
        insert into asesores (usuario_id, agencia_id, codigo_asesor)
        values (:usuario_id, :agencia_id, 'ASESOR001')
        on conflict (codigo_asesor) do update set agencia_id = excluded.agencia_id
        returning id
        """,
        {"usuario_id": asesor_user_id, "agencia_id": agencia_id},
    ).scalar()
    asesor2_user_id = q(db, "select id from usuarios where codigo_empleado = 'ASESOR002'").scalar()
    q(
        db,
        """
        insert into asesores (usuario_id, agencia_id, codigo_asesor)
        values (:usuario_id, :agencia_id, 'ASESOR002')
        on conflict (codigo_asesor) do update set agencia_id = excluded.agencia_id
        """,
        {"usuario_id": asesor2_user_id, "agencia_id": agencia_id},
    )
    asesor3_user_id = q(db, "select id from usuarios where codigo_empleado = 'ASESOR003'").scalar()
    q(
        db,
        """
        insert into asesores (usuario_id, agencia_id, codigo_asesor)
        values (:usuario_id, :agencia_id, 'ASESOR003')
        on conflict (codigo_asesor) do update set agencia_id = excluded.agencia_id
        """,
        {"usuario_id": asesor3_user_id, "agencia_id": agencia_id},
    )
    db.commit()
    return asesor_id, q(db, "select id from productos_credito where codigo = 'MICRO_CAPITAL'").scalar()


def upsert_case(db, caso: dict, asesor_id: str, producto_id: str, include_financial_result: bool) -> None:
    usuario_id = q(
        db,
        """
        insert into usuarios (rol_id, documento, email, nombre, password_hash)
        values (
          (select id from roles where codigo = 'CLIENTE'),
          :documento,
          :email,
          :nombre,
          crypt(:password, gen_salt('bf'))
        )
        on conflict (documento) do update set nombre = excluded.nombre, email = excluded.email, password_hash = excluded.password_hash, activo = true, failed_login_attempts = 0, locked_until = null
        returning id
        """,
        {
            "documento": caso["documento"],
            "email": f"cli.{caso['documento']}@bancoandino-demo.local",
            "nombre": caso["name"],
            "password": cliente_password(caso["documento"]),
        },
    ).scalar()
    cliente_id = q(
        db,
        """
        insert into clientes (usuario_id, documento, telefono, correo, direccion, negocio_nombre)
        values (:usuario_id, :documento, :telefono, :correo, :direccion, :negocio)
        on conflict (documento) do update set
          telefono = excluded.telefono,
          correo = excluded.correo,
          direccion = excluded.direccion,
          negocio_nombre = excluded.negocio_nombre,
          updated_at = now()
        returning id
        """,
        {
            "usuario_id": usuario_id,
            "documento": caso["documento"],
            "telefono": caso["telefono"],
            "correo": f"cli.{caso['documento']}@bancoandino-demo.local",
            "direccion": caso["distrito"],
            "negocio": caso["negocio"],
        },
    ).scalar()
    negocio_id = q(
        db,
        """
        insert into negocios (
          cliente_id, nombre, rubro, distrito, antiguedad_meses, ingreso_mensual, gasto_mensual
        )
        values (
          :cliente_id, :nombre, :rubro, :distrito, :antiguedad, :ingreso, :gasto
        )
        on conflict (cliente_id, nombre) do update set
          rubro = excluded.rubro,
          distrito = excluded.distrito,
          antiguedad_meses = excluded.antiguedad_meses,
          ingreso_mensual = excluded.ingreso_mensual,
          gasto_mensual = excluded.gasto_mensual,
          updated_at = now()
        returning id
        """,
        {
            "cliente_id": cliente_id,
            "nombre": caso["negocio"],
            "rubro": caso["rubro"],
            "distrito": caso["distrito"],
            "antiguedad": caso["antiguedad_meses"],
            "ingreso": caso["ingreso_mensual"],
            "gasto": caso["gasto_mensual"],
        },
    ).scalar()
    expediente = f"BANBIF-EMP-{caso['case_number']:02d}"
    estado = "DESEMBOLSADO" if caso["decision"] in {"APROBADO", "CONDICIONADO"} and include_financial_result else "RECHAZADO"
    solicitud_id = q(
        db,
        """
        insert into solicitudes_credito (
          expediente, caso_numero, cliente_id, asesor_id, producto_id, negocio_id, canal, estado,
          monto, plazo_meses, tea, destino, garantia, seguro_desgravamen, ingresos_mensuales,
          gastos_mensuales, cuota_referencia, monto_aprobado, decision_comite, motivo_rechazo,
          condicion, fecha_desembolso, dia_pago, cuota_mensual_final
        )
        values (
          :expediente, :caso_numero, :cliente_id, :asesor_id, :producto_id, :negocio_id, 'CLIENTE', :estado,
          :monto, :plazo, :tea, :destino, :garantia, :seguro, :ingresos,
          :gastos, :cuota_referencia, :monto_aprobado, :decision, :motivo_rechazo,
          :condicion, :fecha_desembolso, :dia_pago, :cuota_mensual_final
        )
        on conflict (expediente) do update set
          estado = excluded.estado,
          monto_aprobado = excluded.monto_aprobado,
          decision_comite = excluded.decision_comite,
          motivo_rechazo = excluded.motivo_rechazo,
          condicion = excluded.condicion,
          fecha_desembolso = excluded.fecha_desembolso,
          dia_pago = excluded.dia_pago,
          cuota_mensual_final = excluded.cuota_mensual_final,
          updated_at = now()
        returning id
        """,
        {
            "expediente": expediente,
            "caso_numero": caso["case_number"],
            "cliente_id": cliente_id,
            "asesor_id": asesor_id,
            "producto_id": producto_id,
            "negocio_id": negocio_id,
            "estado": estado,
            "monto": caso["monto_solicitado"],
            "plazo": caso["plazo_meses"],
            "tea": caso["tea"],
            "destino": caso["destino"],
            "garantia": caso["garantia"],
            "seguro": caso["seguro_desgravamen"],
            "ingresos": caso["ingreso_mensual"],
            "gastos": caso["gasto_mensual"],
            "cuota_referencia": caso["cuota_referencia"],
            "monto_aprobado": caso["monto_aprobado"],
            "decision": caso["decision"],
            "motivo_rechazo": caso["motivo"] if caso["decision"] == "RECHAZADO" else None,
            "condicion": caso["motivo"] if caso["decision"] == "CONDICIONADO" else None,
            "fecha_desembolso": datetime.strptime(caso["fecha_desembolso"], "%d/%m/%Y").date() if caso["fecha_desembolso"] else None,
            "dia_pago": caso["dia_pago"],
            "cuota_mensual_final": caso["cuota_mensual_final"],
        },
    ).scalar()
    q(
        db,
        """
        insert into cartera_diaria (asesor_id, cliente_id, tipo, prioridad, estado, orden_visita)
        values (:asesor_id, :cliente_id, :tipo, :prioridad, 'GESTIONADO', :orden)
        on conflict do nothing
        """,
        {
            "asesor_id": asesor_id,
            "cliente_id": cliente_id,
            "tipo": caso["tipo_gestion"],
            "prioridad": {"alta": 1, "media": 2, "normal": 3}.get(caso["prioridad"], 3),
            "orden": caso["case_number"],
        },
    )
    cartera_id = q(
        db,
        """
        select id from cartera_diaria
        where asesor_id = :asesor_id and cliente_id = :cliente_id
        order by fecha desc
        limit 1
        """,
        {"asesor_id": asesor_id, "cliente_id": cliente_id},
    ).scalar()
    if cartera_id:
        q(
            db,
            """
            insert into visitas_cliente (cartera_id, asesor_id, resultado, observacion, latitud, longitud)
            select :cartera_id, :asesor_id, :resultado, :observacion, :latitud, :longitud
            where not exists (select 1 from visitas_cliente where cartera_id = :cartera_id)
            """,
            {
                "cartera_id": cartera_id,
                "asesor_id": asesor_id,
                "resultado": caso["resultado_visita"],
                "observacion": f"Visita caso {caso['case_number']} segun PDF.",
                "latitud": caso["latitud"],
                "longitud": caso["longitud"],
            },
        )
    capacidad = caso["ingreso_mensual"] - caso["gasto_mensual"]
    ratio = caso["cuota_referencia"] / capacidad if capacidad > 0 else 999
    q(
        db,
        """
        insert into evaluaciones_credito (
          solicitud_id, capacidad_pago, ingresos_mensuales, gastos_mensuales,
          cuota_estimada, ratio_cuota_capacidad, puntaje, resultado, observacion
        )
        select :solicitud_id, :capacidad, :ingresos, :gastos, :cuota, :ratio, :puntaje, :resultado, :observacion
        where not exists (select 1 from evaluaciones_credito where solicitud_id = :solicitud_id)
        """,
        {
            "solicitud_id": solicitud_id,
            "capacidad": capacidad,
            "ingresos": caso["ingreso_mensual"],
            "gastos": caso["gasto_mensual"],
            "cuota": caso["cuota_referencia"],
            "ratio": ratio,
            "puntaje": caso["puntaje"],
            "resultado": caso["pre_evaluacion"],
            "observacion": "Pre-evaluacion esperada por PDF.",
        },
    )
    buro_resultado = "NO_APTO" if caso["inhabilitado"] or caso["buro"] in {"DUDOSO", "PERDIDA"} else "OBSERVADO" if caso["buro"] != "NORMAL" else "APTO"
    q(
        db,
        """
        insert into buro_consultas (
          solicitud_id, calificacion, entidades_deuda, deuda_total, dias_mora, en_lista_negra, resultado
        )
        select :solicitud_id, :calificacion, :entidades, :deuda, :mora, :lista, :resultado
        where not exists (select 1 from buro_consultas where solicitud_id = :solicitud_id)
        """,
        {
            "solicitud_id": solicitud_id,
            "calificacion": caso["buro"],
            "entidades": caso["entidades_deuda"],
            "deuda": caso["deuda_total"],
            "mora": caso["dias_mora"],
            "lista": caso["inhabilitado"],
            "resultado": buro_resultado,
        },
    )
    for tipo in DOCUMENTOS_REQUERIDOS:
        q(
            db,
            """
            insert into documentos_solicitud (solicitud_id, tipo, storage_path, metadata_json, validado)
            select cast(:solicitud_id as uuid), cast(:tipo as varchar), cast(:storage_path as text), cast(:metadata as jsonb), true
            where not exists (
              select 1 from documentos_solicitud where solicitud_id = cast(:solicitud_id as uuid) and tipo = cast(:tipo as varchar)
            )
            """,
            {
                "solicitud_id": solicitud_id,
                "tipo": tipo,
                "storage_path": f"placeholder/caso_{caso['case_number']:02d}/{tipo.lower()}.jpg",
                "metadata": json.dumps({"placeholder": True, "caso": caso["case_number"]}),
            },
        )
    q(
        db,
        """
        insert into firmas_solicitud (solicitud_id, storage_path, consentimiento)
        select cast(:solicitud_id as uuid), cast(:storage_path as text), true
        where not exists (select 1 from firmas_solicitud where solicitud_id = cast(:solicitud_id as uuid))
        """,
        {"solicitud_id": solicitud_id, "storage_path": f"placeholder/caso_{caso['case_number']:02d}/firma.png"},
    )
    q(
        db,
        """
        insert into comite_decisiones (solicitud_id, decision, motivo, monto_aprobado)
        select cast(:solicitud_id as uuid), cast(:decision as varchar), cast(:motivo as text), :monto_aprobado
        where not exists (select 1 from comite_decisiones where solicitud_id = cast(:solicitud_id as uuid))
        """,
        {
            "solicitud_id": solicitud_id,
            "decision": caso["decision"],
            "motivo": caso["motivo"],
            "monto_aprobado": caso["monto_aprobado"],
        },
    )
    for event in EVENTOS_FLUJO:
        q(
            db,
            """
            insert into sync_outbox (tipo_evento, entidad, entidad_id, payload_json, estado)
            select cast(:evento as varchar), 'solicitudes_credito', cast(:solicitud_id as uuid), cast(:payload as jsonb), 'PROCESADO'
            where not exists (
              select 1 from sync_outbox
              where tipo_evento = cast(:evento as varchar) and entidad_id = cast(:solicitud_id as uuid)
            )
            """,
            {
                "evento": event,
                "solicitud_id": solicitud_id,
                "payload": json.dumps({"caso": caso["case_number"], "expediente": expediente, "decision": caso["decision"]}),
            },
        )
    if caso["decision"] == "RECHAZADO" or not include_financial_result:
        q(db, "delete from cronograma_credito where credito_id in (select id from creditos where solicitud_id = :id)", {"id": solicitud_id})
        q(db, "delete from creditos where solicitud_id = :id", {"id": solicitud_id})
        return
    monto_aprobado = caso["monto_aprobado"] or caso["monto_solicitado"]
    fecha_desembolso = datetime.strptime(caso["fecha_desembolso"], "%d/%m/%Y").date()
    credito_id = q(
        db,
        """
        insert into creditos (
          solicitud_id, cliente_id, producto_id, monto_aprobado, saldo_pendiente, plazo_meses, tea, fecha_desembolso
        )
        values (:solicitud_id, :cliente_id, :producto_id, :monto, :monto, :plazo, :tea, :fecha)
        on conflict (solicitud_id) do update set
          monto_aprobado = excluded.monto_aprobado,
          saldo_pendiente = excluded.saldo_pendiente,
          plazo_meses = excluded.plazo_meses,
          tea = excluded.tea,
          fecha_desembolso = excluded.fecha_desembolso
        returning id
        """,
        {
            "solicitud_id": solicitud_id,
            "cliente_id": cliente_id,
            "producto_id": producto_id,
            "monto": monto_aprobado,
            "plazo": caso["plazo_meses"],
            "tea": caso["tea"],
            "fecha": fecha_desembolso,
        },
    ).scalar()
    q(db, "delete from cronograma_credito where credito_id = :id", {"id": credito_id})
    simulacion = simular_credito(SimulacionCreditoRequest(monto=monto_aprobado, plazo_meses=caso["plazo_meses"], tea=caso["tea"]))
    for cuota in simulacion.cronograma:
        fecha_pago = (fecha_desembolso + relativedelta(months=cuota.numero_cuota)).replace(day=min(caso["dia_pago"], 28))
        q(
            db,
            """
            insert into cronograma_credito (credito_id, numero_cuota, fecha_vencimiento, capital, interes, cuota, saldo)
            values (:credito_id, :numero, :fecha, :capital, :interes, :cuota, :saldo)
            """,
            {
                "credito_id": credito_id,
                "numero": cuota.numero_cuota,
                "fecha": fecha_pago,
                "capital": cuota.capital,
                "interes": cuota.interes,
                "cuota": cuota.cuota,
                "saldo": cuota.saldo,
            },
        )
    q(
        db,
        """
        insert into desembolsos (solicitud_id, credito_id, monto, fecha_desembolso, dia_pago)
        values (:solicitud_id, :credito_id, :monto, :fecha, :dia)
        on conflict (solicitud_id) do update set monto = excluded.monto, fecha_desembolso = excluded.fecha_desembolso
        """,
        {"solicitud_id": solicitud_id, "credito_id": credito_id, "monto": monto_aprobado, "fecha": fecha_desembolso, "dia": caso["dia_pago"]},
    )
    q(
        db,
            """
            insert into movimientos (cliente_id, credito_id, tipo, descripcion, monto)
        select cast(:cliente_id as uuid), cast(:credito_id as uuid), 'DESEMBOLSO', cast(:descripcion as text), :monto
        where not exists (select 1 from movimientos where credito_id = cast(:credito_id as uuid) and tipo = 'DESEMBOLSO')
        """,
        {
            "cliente_id": cliente_id,
            "credito_id": credito_id,
            "descripcion": f"Desembolso caso {caso['case_number']} BanBif",
            "monto": monto_aprobado,
        },
    )
    q(
        db,
            """
            insert into notificaciones (cliente_id, titulo, mensaje)
        select cast(:cliente_id as uuid), 'Credito desembolsado', cast(:mensaje as text)
        where not exists (select 1 from notificaciones where cliente_id = cast(:cliente_id as uuid) and mensaje = cast(:mensaje as text))
        """,
        {"cliente_id": cliente_id, "mensaje": f"Expediente {expediente} desembolsado por S/ {monto_aprobado:.2f}."},
    )
    for event in ["CREDITO_DESEMBOLSADO", "CRONOGRAMA_GENERADO"]:
        q(
            db,
            """
            insert into sync_outbox (tipo_evento, entidad, entidad_id, payload_json, estado)
            select cast(:evento as varchar), 'creditos', cast(:credito_id as uuid), cast(:payload as jsonb), 'PROCESADO'
            where not exists (select 1 from sync_outbox where tipo_evento = cast(:evento as varchar) and entidad_id = cast(:credito_id as uuid))
            """,
            {"evento": event, "credito_id": credito_id, "payload": json.dumps({"caso": caso["case_number"], "monto": monto_aprobado})},
        )
    q(db, "insert into sync_log (resultado, error) values ('OK', :msg)", {"msg": f"Caso {caso['case_number']} cargado y promovido."})
    q(db, "insert into cr_clientes select * from clientes where id = :id on conflict do nothing", {"id": cliente_id})
    q(db, "insert into cr_creditos select * from creditos where id = :id on conflict do nothing", {"id": credito_id})
    q(db, "insert into cr_cronograma select * from cronograma_credito where credito_id = :id on conflict do nothing", {"id": credito_id})
    q(db, "insert into cr_movimientos select * from movimientos where credito_id = :id on conflict do nothing", {"id": credito_id})


def seed_database(db, label: str, include_financial_result: bool) -> None:
    ensure_schema(db)
    asesor_id, producto_id = ensure_catalog(db)
    for caso in CASOS_CREDITO_EMPRESARIAL:
        q(
            db,
            """
            insert into credito_casos_demo (
              caso_numero, documento, cliente_nombre, payload_json, decision_esperada,
              monto_solicitado, monto_aprobado, cuota_mensual_final
            )
            values (:caso, :documento, :nombre, cast(:payload as jsonb), :decision, :monto, :monto_aprobado, :cuota)
            on conflict (caso_numero) do update set
              payload_json = excluded.payload_json,
              decision_esperada = excluded.decision_esperada,
              monto_aprobado = excluded.monto_aprobado,
              cuota_mensual_final = excluded.cuota_mensual_final,
              updated_at = now()
            """,
            {
                "caso": caso["case_number"],
                "documento": caso["documento"],
                "nombre": caso["name"],
                "payload": json.dumps(caso),
                "decision": caso["decision"],
                "monto": caso["monto_solicitado"],
                "monto_aprobado": caso["monto_aprobado"],
                "cuota": caso["cuota_mensual_final"],
            },
        )
        upsert_case(db, caso, asesor_id, producto_id, include_financial_result)
    db.commit()
    print(f"OK {label}: 30 casos cargados")


def main() -> None:
    if ClientesSessionLocal is None or VentasSessionLocal is None:
        raise SystemExit("CLIENTES_DATABASE_URL y VENTAS_DATABASE_URL deben estar configuradas.")
    with ClientesSessionLocal() as clientes_db:
        seed_database(clientes_db, "CLIENTES", include_financial_result=True)
    with VentasSessionLocal() as ventas_db:
        seed_database(ventas_db, "VENTAS", include_financial_result=True)


if __name__ == "__main__":
    main()
