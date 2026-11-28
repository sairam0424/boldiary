ARG PY_IMAGE=python:3.12.16-slim-trixie@sha256:191083cdf6c7bda8c76158983163ead5d5cf7b77cf3033e805bb0f5296f51b4b

FROM ${PY_IMAGE} AS models
COPY models/ /src/
RUN cd /src && sha256sum -c SHA256SUMS \
 && mkdir -p /out/vosk /out/piper \
 && python -c "import glob, zipfile; [zipfile.ZipFile(z).extractall('/out/vosk') for z in glob.glob('vosk/*.zip')]" \
 && cp piper/*.onnx piper/*.onnx.json /out/piper/

FROM ${PY_IMAGE} AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1 \
    OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 HOME=/tmp \
    BOLDIARY_PORT=3000 BOLDIARY_DATA_DIR=/data BOLDIARY_MODEL_DIR=/models BOLDIARY_FIXTURES_DIR=/app/fixtures
RUN apt-get update \
 && apt-get install -y --no-install-recommends libatomic1 \
 && rm -rf /var/lib/apt/lists/* \
 && groupadd --system --gid 10001 boldiary \
 && useradd --system --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin boldiary \
 && mkdir /data && chown 10001:10001 /data
WORKDIR /app
COPY requirements-build.txt requirements.txt ./
RUN pip install --require-hashes -r requirements-build.txt \
 && pip install --no-build-isolation --require-hashes -r requirements.txt \
 && pip uninstall -y setuptools
COPY --from=models /out /models

FROM base AS test
COPY requirements-dev.txt pyproject.toml .env.example docker-compose.yml Dockerfile .gitignore .dockerignore ./
RUN pip install -r requirements-dev.txt \
 && python -c "import vosk, onnxruntime, piper, flask"
COPY models ./models
COPY app ./app
COPY fixtures ./fixtures
COPY scripts ./scripts
COPY tests ./tests
COPY README.md ./README.md
COPY docs ./docs
CMD ["python", "-m", "pytest", "-q", "--ignore=tests/e2e", "--ignore=tests/meta"]

FROM base AS runtime
COPY app ./app
COPY fixtures ./fixtures
USER 10001:10001
EXPOSE 3000
HEALTHCHECK --interval=5s --timeout=5s --start-period=90s --retries=10 \
  CMD ["python", "-m", "app.healthcheck"]
CMD ["python", "-m", "app"]
