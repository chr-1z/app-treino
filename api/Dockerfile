# Imagem única que serve API JSON e painel web (ver main.py).
# slim, não alpine: o psycopg[binary] e o argon2-cffi têm wheels para
# glibc; no musl do alpine a instalação cai para compilação da fonte e o
# build passa de dez minutos no Render Free.
FROM python:3.12-slim

# Sem .pyc no disco e log sem buffer: o log sem buffer é o que permite
# ver no painel do Render o que aconteceu antes de um reinício.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

# WORKDIR /app porque o código usa caminhos relativos ("app/templates",
# "app/static"). Assim o layout aqui dentro é igual ao do repositório.
WORKDIR /app

# Dependências antes do código: enquanto o pyproject.toml não muda, o
# Docker reaproveita esta camada e o deploy leva segundos em vez de minutos.
COPY pyproject.toml ./
RUN pip install --upgrade pip && pip install .

COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app

# Usuário sem privilégios: se algum dia uma dependência for comprometida,
# ela não roda como root.
RUN useradd --create-home --uid 10001 treino && chown -R treino:treino /app
USER treino

EXPOSE 8000

# Um worker só. Em 0,1 vCPU e 512 MB do Render Free, dois workers apenas
# dobram o consumo de memória e disputam a mesma fração de CPU — e o
# tráfego é de um único usuário.
# As migrações rodam aqui, não no build: o build não tem acesso ao banco.
CMD ["sh", "-c", "alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --workers 1"]
