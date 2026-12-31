FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
# Processo sem root; /data guarda o cofre de MFA (volume em produção).
RUN useradd --create-home --uid 10001 lordam && mkdir /data && chown lordam:lordam /data
USER lordam
EXPOSE 8000
# Um único processo de propósito: o agendador de jobs e o limite de
# requisições vivem na memória do processo.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers"]
