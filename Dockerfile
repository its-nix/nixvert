FROM python:3.13-slim@sha256:70729b46c69b4f1e97c4822c1af3df53a1476cf5ddc6c087c0c10bc3a5678c2f
WORKDIR /app
ENV NIXVERT_MEDIA_DIR=/private-media
COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock
COPY pyproject.toml ./
COPY src ./src
RUN pip install --no-cache-dir --no-deps . && useradd --uid 10001 --create-home worker && mkdir /private-media && chown worker:worker /private-media
COPY config ./config
USER worker
HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 CMD ["nixvert", "health"]
ENTRYPOINT ["nixvert"]
CMD ["health"]
