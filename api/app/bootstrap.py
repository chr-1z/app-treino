"""Contas criadas na subida do servidor.

O projeto não tem tela de cadastro, de propósito: é de um usuário só. Então
as duas contas nascem aqui, quando o serviço sobe:

* a do dono, a partir de OWNER_EMAIL e OWNER_PASSWORD (definidas no painel
  do Render, nunca no repositório);
* a demo, com os dados de exemplo.

Tudo é idempotente: se a conta já existe, nada muda. Sem isso cada deploy
(e cada volta da hibernação) reescreveria a senha ou apagaria a demo.
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings
from app.models import UserAccount
from app.security import hash_password
from app.seed_demo import EMAIL_DEMO, seed_demo


def garantir_contas(db: Session, s: Settings) -> None:
    if s.owner_email and s.owner_password:
        email = s.owner_email.strip().lower()
        if db.scalar(select(UserAccount).where(UserAccount.email == email)) is None:
            db.add(
                UserAccount(
                    email=email,
                    password_hash=hash_password(s.owner_password, s),
                    role="admin",
                    display_name=email.split("@")[0],
                    sync_version=1,
                )
            )
            db.commit()
    if db.scalar(select(UserAccount).where(UserAccount.email == EMAIL_DEMO)) is None:
        seed_demo(db)
        db.commit()
