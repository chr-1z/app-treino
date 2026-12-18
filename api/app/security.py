"""Senhas, tokens e as dependências de autorização usadas pelos routers.

Três decisões moram aqui e valem a explicação:

1. Argon2id em vez de bcrypt. O bcrypt trunca a senha em 72 bytes e não tem
   custo de memória, o que o deixa barato de quebrar em GPU. O preço é que
   Argon2 come RAM, e o Render Free só tem 512 MB — por isso os parâmetros
   vêm de Settings e não ficam cravados no código: dá para baixar a memória
   sem tocar em nada aqui.

2. O access token é um JWT curto (15 min) e o refresh é um valor opaco. JWT
   não dá para revogar: uma vez assinado, vale até expirar. Então o que o
   usuário consegue revogar (logout, vazamento) é o refresh, que vive no
   banco; o JWT só precisa durar pouco.

3. Do refresh só guardamos o SHA-256. Se alguém ler a tabela, não consegue
   usar nada. Aqui o SHA-256 puro basta (ao contrário da senha): o valor tem
   48 bytes aleatórios, não existe dicionário que o alcance por força bruta.
"""

from __future__ import annotations

import hashlib
import secrets
import uuid
from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from argon2 import PasswordHasher, Type
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from fastapi import Depends, Request
from fastapi.responses import JSONResponse
from fastapi.routing import APIRoute
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models import RefreshToken, UserAccount

# --------------------------------------------------------------------------
# Erros no formato RFC 9457 (application/problem+json)
# --------------------------------------------------------------------------

# Usamos URNs e não URLs: uma URL precisaria de uma página de verdade para
# não virar link quebrado na documentação do erro.
TIPO_BASE = "urn:app-treino:erro:"


class ProblemException(Exception):
    """Erro de negócio que vira um application/problem+json.

    Não herda de HTTPException de propósito: o tratador padrão do FastAPI
    responderia {"detail": ...} em application/json, que não é o formato
    combinado. Quem converte é ProblemRoute, logo abaixo.
    """

    def __init__(
        self,
        status: int,
        title: str,
        detail: str,
        tipo: str = "erro",
        headers: dict[str, str] | None = None,
    ) -> None:
        self.status = status
        self.title = title
        self.detail = detail
        self.tipo = f"{TIPO_BASE}{tipo}"
        self.headers = headers or {}
        super().__init__(detail)

    def to_response(self) -> JSONResponse:
        return JSONResponse(
            status_code=self.status,
            media_type="application/problem+json",
            headers=self.headers,
            content={
                "type": self.tipo,
                "title": self.title,
                "status": self.status,
                "detail": self.detail,
            },
        )


class ProblemRoute(APIRoute):
    """Classe de rota que traduz ProblemException em problem+json.

    É feito na rota, e não com app.add_exception_handler, para que o router
    seja autocontido: quem fizer `include_router` não precisa lembrar de
    registrar tratador nenhum. E como as dependências são resolvidas dentro
    deste mesmo handler, erros levantados por get_current_user também caem
    aqui.
    """

    def get_route_handler(self) -> Callable[[Request], Any]:
        handler_original = super().get_route_handler()

        async def handler(request: Request) -> Any:
            try:
                return await handler_original(request)
            except ProblemException as exc:
                return exc.to_response()

        return handler


# --------------------------------------------------------------------------
# Senhas
# --------------------------------------------------------------------------


def _hasher(settings: Settings | None = None) -> PasswordHasher:
    s = settings or get_settings()
    return PasswordHasher(
        time_cost=s.argon2_time_cost,
        memory_cost=s.argon2_memory_cost,
        parallelism=s.argon2_parallelism,
        type=Type.ID,  # Argon2id: equilibra resistência a GPU e a side-channel
    )


def hash_password(password: str, settings: Settings | None = None) -> str:
    return _hasher(settings).hash(password)


def verify_password(
    password: str, password_hash: str, settings: Settings | None = None
) -> tuple[bool, bool]:
    """Devolve (senha_confere, precisa_reemitir_hash).

    O segundo valor existe porque os parâmetros do Argon2 vêm da config e
    podem mudar (subir a memória quando sair do Render Free, por exemplo).
    Como só no login temos a senha em claro, é o único momento em que dá
    para regravar o hash com os parâmetros novos.
    """
    ph = _hasher(settings)
    try:
        ph.verify(password_hash, password)
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return False, False
    return True, ph.check_needs_rehash(password_hash)


# --------------------------------------------------------------------------
# Access token (JWT)
# --------------------------------------------------------------------------


def create_access_token(
    user_id: uuid.UUID | str, role: str, settings: Settings | None = None
) -> str:
    s = settings or get_settings()
    agora = datetime.now(UTC)
    payload = {
        "sub": str(user_id),
        "role": role,
        "iat": int(agora.timestamp()),
        "exp": int((agora + timedelta(minutes=s.access_token_minutes)).timestamp()),
    }
    # jose nao tem stubs, entao encode() devolve Any. O contrato da
    # biblioteca e str; declaramos isso em vez de propagar Any.
    token: str = jwt.encode(payload, s.jwt_secret, algorithm=s.jwt_algorithm)
    return token


def decode_access_token(token: str, settings: Settings | None = None) -> dict[str, Any]:
    """Valida assinatura e expiração. Token ruim vira 401 em problem+json."""
    s = settings or get_settings()
    try:
        claims: dict[str, Any] = jwt.decode(token, s.jwt_secret, algorithms=[s.jwt_algorithm])
        return claims
    except JWTError as exc:
        raise ProblemException(
            status=401,
            title="Não autenticado",
            detail="Token de acesso inválido ou expirado.",
            tipo="token-invalido",
            headers={"WWW-Authenticate": "Bearer"},
        ) from exc


# --------------------------------------------------------------------------
# Refresh token (opaco + rotação com detecção de reúso)
# --------------------------------------------------------------------------


def _hash_refresh(valor: str) -> str:
    return hashlib.sha256(valor.encode("utf-8")).hexdigest()


def emitir_refresh_token(
    db: Session,
    user: UserAccount,
    family_id: uuid.UUID | None = None,
    settings: Settings | None = None,
) -> str:
    """Cria um refresh novo e devolve o valor em claro (só aqui ele existe)."""
    s = settings or get_settings()
    valor = secrets.token_urlsafe(48)
    agora = datetime.now(UTC)
    db.add(
        RefreshToken(
            id=uuid.uuid4(),
            user_id=user.id,
            family_id=family_id or uuid.uuid4(),
            token_hash=_hash_refresh(valor),
            expires_at=agora + timedelta(days=s.refresh_token_days),
            created_at=agora,
        )
    )
    db.flush()
    return valor


def _erro_refresh() -> ProblemException:
    return ProblemException(
        status=401,
        title="Sessão inválida",
        detail="Refresh token inválido, expirado ou já utilizado.",
        tipo="refresh-invalido",
    )


def revogar_familia(db: Session, family_id: uuid.UUID) -> None:
    agora = datetime.now(UTC)
    tokens = db.scalars(
        select(RefreshToken).where(
            RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None)
        )
    ).all()
    for t in tokens:
        t.revoked_at = agora


def rotacionar_refresh_token(
    db: Session, valor: str, settings: Settings | None = None
) -> tuple[UserAccount, str]:
    """Troca um refresh válido por um novo, na mesma família.

    Se chegar um token que JÁ foi revogado, é porque alguém usou duas vezes o
    mesmo valor — ou o legítimo depois do ladrão, ou o contrário. Não dá para
    saber qual dos dois é o dono, então a única saída segura é derrubar a
    família inteira e obrigar um login novo.
    """
    registro = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == _hash_refresh(valor))
    )
    if registro is None:
        raise _erro_refresh()

    if registro.revoked_at is not None:
        revogar_familia(db, registro.family_id)
        db.commit()
        raise ProblemException(
            status=401,
            title="Sessão revogada",
            detail=(
                "Este refresh token já havia sido usado. Por segurança, todas as "
                "sessões desta origem foram encerradas. Faça login novamente."
            ),
            tipo="refresh-reutilizado",
        )

    expira = registro.expires_at
    if expira.tzinfo is None:  # SQLite devolve datetime ingênuo
        expira = expira.replace(tzinfo=UTC)
    if expira <= datetime.now(UTC):
        raise _erro_refresh()

    user = db.get(UserAccount, registro.user_id)
    if user is None:
        raise _erro_refresh()

    registro.revoked_at = datetime.now(UTC)
    novo = emitir_refresh_token(db, user, family_id=registro.family_id, settings=settings)
    db.commit()
    return user, novo


def revogar_refresh_token(db: Session, valor: str) -> None:
    """Logout. Silencioso de propósito: dizer que o token não existe só
    ajudaria alguém a sondar valores."""
    registro = db.scalar(
        select(RefreshToken).where(RefreshToken.token_hash == _hash_refresh(valor))
    )
    if registro is not None and registro.revoked_at is None:
        registro.revoked_at = datetime.now(UTC)
    db.commit()


# --------------------------------------------------------------------------
# Dependências
# --------------------------------------------------------------------------

# auto_error=False para que a falta do header também vire problem+json, e não
# o {"detail": "Not authenticated"} padrão do FastAPI.
_bearer = HTTPBearer(auto_error=False)


def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer),
    db: Session = Depends(get_db),
) -> UserAccount:
    if credentials is None or not credentials.credentials:
        raise ProblemException(
            status=401,
            title="Não autenticado",
            detail="Envie o token de acesso no cabeçalho Authorization: Bearer <token>.",
            tipo="sem-token",
            headers={"WWW-Authenticate": "Bearer"},
        )

    payload = decode_access_token(credentials.credentials)
    try:
        user_id = uuid.UUID(str(payload.get("sub")))
    except ValueError as exc:
        raise ProblemException(
            status=401,
            title="Não autenticado",
            detail="Token de acesso inválido.",
            tipo="token-invalido",
        ) from exc

    user = db.get(UserAccount, user_id)
    if user is None or user.deleted_at is not None:
        # Token assinado mas conta removida: 401, não 404 — não confirmamos
        # a existência de conta nenhuma.
        raise ProblemException(
            status=401,
            title="Não autenticado",
            detail="Token de acesso inválido.",
            tipo="token-invalido",
        )
    return user


def require_role(*roles: str) -> Callable[[UserAccount], UserAccount]:
    """Dependência que exige um dos papéis informados."""

    def dependencia(user: UserAccount = Depends(get_current_user)) -> UserAccount:
        if user.role not in roles:
            raise ProblemException(
                status=403,
                title="Acesso negado",
                detail=f"Esta operação exige um dos papéis: {', '.join(roles)}.",
                tipo="papel-insuficiente",
            )
        return user

    return dependencia


def bloquear_escrita_demo(
    request: Request, user: UserAccount = Depends(get_current_user)
) -> UserAccount:
    """Conta demo é somente leitura: qualquer método diferente de GET é 403.

    Fica como dependência, e não como middleware, porque o middleware rodaria
    antes da autenticação — não haveria como saber o papel de quem chamou sem
    decodificar o token duas vezes. Os outros routers reusam esta dependência
    no lugar de get_current_user.
    """
    if user.role == "demo" and request.method not in ("GET", "HEAD", "OPTIONS"):
        raise ProblemException(
            status=403,
            title="Conta de demonstração",
            detail=(
                "A conta de demonstração é somente leitura: você pode navegar e ver "
                "os gráficos, mas não criar, alterar nem apagar dados. Crie uma conta "
                "própria para registrar seus treinos."
            ),
            tipo="demo-somente-leitura",
        )
    return user


# Nome curto para os outros routers: `Depends(usuario_atual)` autentica e já
# barra escrita da demo de uma vez só.
usuario_atual = bloquear_escrita_demo


# Alias em inglês. Os routers de sincronização foram escritos contra este nome
# enquanto este módulo ainda não existia; manter os dois evita um import
# condicional espalhado pelo projeto.
block_demo_writes = bloquear_escrita_demo
