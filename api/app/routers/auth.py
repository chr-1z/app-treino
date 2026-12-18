"""Rotas de autenticação: /v1/auth/login, /refresh, /logout e /me.

Duas proteções convivem aqui e é importante não confundi-las:

- Rate limit por IP (5/min): segura a enxurrada, mas um atacante com vários
  IPs passa por ele.
- Bloqueio da conta após 10 falhas seguidas: segura o ataque distribuído
  contra UMA conta, que é o caso real de um app de usuário único.

Nenhuma das duas revela se o e-mail existe. Toda falha de login devolve
exatamente a mesma resposta.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, Request
from limits import parse as parse_limite
from slowapi import Limiter
from slowapi.util import get_remote_address
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.database import get_db
from app.models import UserAccount
from app.schemas.auth import LoginRequest, RefreshRequest, TokenPair, UserOut
from app.security import (
    ProblemException,
    ProblemRoute,
    bloquear_escrita_demo,
    create_access_token,
    emitir_refresh_token,
    hash_password,
    revogar_refresh_token,
    rotacionar_refresh_token,
    verify_password,
)

router = APIRouter(prefix="/v1/auth", tags=["auth"], route_class=ProblemRoute)

# Armazenamento em memória: com um processo só no Render Free, Redis seria
# uma dependência paga para resolver um problema que não existe. O contador
# some quando o serviço hiberna — o bloqueio de conta, que fica no banco, é
# que é a proteção de verdade.
limiter = Limiter(key_func=get_remote_address)
LIMITE_LOGIN = parse_limite("5/minute")

MAX_FALHAS = 10
MINUTOS_BLOQUEIO = 15


def limite_login(request: Request) -> None:
    """Checa o rate limit usando o Limiter do slowapi direto.

    O decorador @limiter.limit exige que o app tenha registrado
    app.state.limiter e o tratador de RateLimitExceeded. Chamar a estratégia
    aqui mantém o router autocontido e deixa o erro já em problem+json.
    """
    chave = get_remote_address(request)
    if not limiter.limiter.hit(LIMITE_LOGIN, "login", chave):
        raise ProblemException(
            status=429,
            title="Muitas tentativas",
            detail="Limite de 5 tentativas de login por minuto. Tente de novo em instantes.",
            tipo="rate-limit",
            headers={"Retry-After": "60"},
        )


def _erro_credenciais() -> ProblemException:
    """Resposta única para senha errada, e-mail inexistente e conta apagada.

    Mensagens diferentes transformariam o login num validador de e-mails
    cadastrados, que é meio caminho andado para um ataque dirigido.
    """
    return ProblemException(
        status=401,
        title="Falha na autenticação",
        detail="Credenciais inválidas.",
        tipo="credenciais-invalidas",
    )


def _aware(valor: datetime | None) -> datetime | None:
    """SQLite guarda datetime sem fuso; Postgres com. Normaliza para comparar."""
    if valor is None:
        return None
    return valor if valor.tzinfo else valor.replace(tzinfo=UTC)


def _par_de_tokens(db: Session, user: UserAccount, settings: Settings) -> TokenPair:
    return TokenPair(
        access_token=create_access_token(user.id, user.role, settings=settings),
        refresh_token=emitir_refresh_token(db, user, settings=settings),
        expires_in=settings.access_token_minutes * 60,
    )


@router.post("/login", response_model=TokenPair, dependencies=[Depends(limite_login)])
def login(
    dados: LoginRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenPair:
    user = db.scalar(
        select(UserAccount).where(
            UserAccount.email == dados.email.lower(), UserAccount.deleted_at.is_(None)
        )
    )

    if user is None:
        # Nem tentamos economizar tempo aqui: verificar um hash descartável
        # evita que a diferença de duração entregue que o e-mail não existe.
        verify_password(dados.password, hash_password("usuario-inexistente", settings), settings)
        raise _erro_credenciais()

    bloqueio = _aware(user.locked_until)
    if bloqueio is not None and bloqueio > datetime.now(UTC):
        raise ProblemException(
            status=423,
            title="Conta temporariamente bloqueada",
            detail=(
                "Muitas tentativas de login falharam. A conta está bloqueada por alguns "
                "minutos. Aguarde e tente novamente."
            ),
            tipo="conta-bloqueada",
        )

    ok, precisa_rehash = verify_password(dados.password, user.password_hash, settings)
    if not ok:
        user.failed_attempts += 1
        if user.failed_attempts >= MAX_FALHAS:
            user.locked_until = datetime.now(UTC) + timedelta(minutes=MINUTOS_BLOQUEIO)
        db.commit()
        raise _erro_credenciais()

    user.failed_attempts = 0
    user.locked_until = None
    if precisa_rehash:
        user.password_hash = hash_password(dados.password, settings)

    tokens = _par_de_tokens(db, user, settings)
    db.commit()
    return tokens


@router.post("/refresh", response_model=TokenPair)
def refresh(
    dados: RefreshRequest,
    db: Session = Depends(get_db),
    settings: Settings = Depends(get_settings),
) -> TokenPair:
    """Rotaciona: o token apresentado morre e nasce outro na mesma família."""
    user, novo_refresh = rotacionar_refresh_token(db, dados.refresh_token, settings=settings)
    return TokenPair(
        access_token=create_access_token(user.id, user.role, settings=settings),
        refresh_token=novo_refresh,
        expires_in=settings.access_token_minutes * 60,
    )


@router.post("/logout", status_code=204)
def logout(dados: RefreshRequest, db: Session = Depends(get_db)) -> None:
    """Revoga só o token enviado, não a família: sair no celular não pode
    derrubar a sessão da web."""
    revogar_refresh_token(db, dados.refresh_token)


@router.get("/me", response_model=UserOut)
def me(user: UserAccount = Depends(bloquear_escrita_demo)) -> UserOut:
    return UserOut.model_validate(user)
