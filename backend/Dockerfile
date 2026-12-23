FROM python:3.11-slim

RUN apt-get update && apt-get install -y --no-install-recommends \
    ffmpeg \
    libsndfile1 \
    gcc \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

ENV PYTHONPATH=/app
ENV PYTHONUNBUFFERED=1
ENV PIP_TRUSTED_HOST="pypi.org files.pythonhosted.org pypi.python.org"

RUN --mount=type=cache,target=/root/.cache/pip pip install setuptools wheel

COPY requirements.txt requirements-audio.txt ./

# crepe needs setuptools visible at build time, hence --no-build-isolation
RUN --mount=type=cache,target=/root/.cache/pip pip install --no-build-isolation crepe==0.0.16

# heavy audio libs (tensorflow, librosa, scipy, ...) then the core deps last
RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements-audio.txt

RUN --mount=type=cache,target=/root/.cache/pip pip install -r requirements.txt

# Pre-warm CREPE 'tiny' weights into the image so ephemeral Cloud Run Jobs avoid runtime downloads
RUN python -c "import numpy as np, crepe; crepe.predict(np.zeros(16000, dtype=np.float32), 16000, model_capacity='tiny', step_size=20, verbose=0)"

COPY . .

RUN mkdir -p uploads

EXPOSE 8000

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
