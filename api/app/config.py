"""Configuração lida do ambiente.

Nada de segredo fica no repositório: no Render as variáveis vão no painel,
e em desenvolvimento num arquivo .env que o .gitignore ignora.
"""

from functools import lru_cache
from typing import Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # Banco
    database_url: str = "postgresql+psycopg://treino:treino@localhost:5432/treino"

    @field_validator("database_url")
    @classmethod
    def _usar_psycopg3(cls, url: str) -> str:
        """O Neon entrega `postgresql://...`, e com esse prefixo o SQLAlchemy
        procura o psycopg2, que não está instalado. Trocar aqui deixa colar a
        string do Neon no Render exatamente como ela vem."""
        for prefixo in ("postgres://", "postgresql://"):
            if url.startswith(prefixo):
                return "postgresql+psycopg://" + url[len(prefixo) :]
        return url

    # Autenticação
    jwt_secret: str = "troque-isto-em-producao"
    jwt_algorithm: str = "HS256"
    access_token_minutes: int = 15
    refresh_token_days: int = 30

    # Argon2id. Valores conservadores para caber em 0,1 vCPU e 512 MB do Render Free.
    # Se o login passar de ~500 ms, reduza memory_cost antes de reduzir time_cost.
    argon2_time_cost: int = 3
    argon2_memory_cost: int = 65536  # 64 MB
    argon2_parallelism: int = 4

    # Aplicação
    environment: Literal["dev", "prod"] = "dev"
    # Conta do dono, criada na subida (ver app/bootstrap.py). Vazias = não cria.
    # Desligado por padrão para testes e dev local não tocarem num banco real.
    bootstrap_contas: bool = False
    owner_email: str = ""
    owner_password: str = ""
    cors_origins: str = "http://localhost:8000"
    # Keep-alive interno (ver app/keep_alive.py). O Render injeta
    # RENDER_EXTERNAL_URL sozinho em todo serviço web; vazio significa que não
    # estamos no Render e o laço nem começa.
    render_external_url: str = ""
    keep_alive_interno: bool = True

    sync_page_size: int = 500
    idempotency_ttl_hours: int = 24

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
