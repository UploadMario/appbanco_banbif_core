from sqlalchemy.orm import Session

from app.repositories.banking_repository import BankingRepository


class SyncService:
    def __init__(self, db: Session):
        self.db = db
        self.repo = BankingRepository(db)

    def outbox(self) -> dict:
        data = self.repo.many("select * from sync_outbox order by fecha_creacion desc limit 200")
        return {"success": True, "data": data}

    def logs(self) -> dict:
        data = self.repo.many("select * from sync_log order by created_at desc limit 200")
        return {"success": True, "data": data}

    def promover(self) -> dict:
        items = self.repo.many("select * from sync_outbox where estado = 'PENDIENTE' order by fecha_creacion asc limit 100")
        for item in items:
            self.repo.execute(
                """
                update sync_outbox
                set estado = 'PROCESADO', fecha_procesado = now(), intentos = intentos + 1
                where id = :id
                """,
                {"id": item["id"]},
            )
            self.repo.execute(
                "insert into sync_log (outbox_id, resultado, error) values (:id, 'OK', null)",
                {"id": item["id"]},
            )
        self.db.commit()
        return {"success": True, "procesados": len(items)}
