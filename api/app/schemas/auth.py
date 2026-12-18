"""Contratos de entrada e saída das rotas de autenticação (Pydantic v2).

Os schemas são o limite entre o mundo externo e os models: nada de
SQLAlchemy sai daqui, para não vazar password_hash, failed_attempts ou
qualquer outro campo interno por descuido.
"""

from __future__ import annotations

import uuid

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    # min_length aqui serve para barrar o campo vazio, não para medir força:
    # a regra de senha forte é do cadastro, e essa validação nunca pode
    # diferenciar "senha curta" de "senha errada" na resposta do login.
    password: str = Field(min_length=1, max_length=256)


class TokenPair(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    # Em segundos, para o app agendar a renovação sem precisar abrir o JWT.
    expires_in: int


class RefreshRequest(BaseModel):
    refresh_token: str = Field(min_length=1, max_length=512)


class UserOut(BaseModel):
    # from_attributes permite montar direto do model do SQLAlchemy.
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    email: EmailStr
    role: str
    display_name: str
