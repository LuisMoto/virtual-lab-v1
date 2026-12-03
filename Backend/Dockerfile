# Backend image. Build from Backend/:
#   docker build -t virtual-lab-backend .
# Run:
#   docker run --rm -p 8000:8000 virtual-lab-backend
# or, equivalently:
#   docker compose up --build
#
# The server listens on 0.0.0.0, so any device on the same network, such as a
# standalone VR headset, can reach it through the host's LAN address.

FROM python:3.10-slim

# Unbuffered output makes progress lines visible immediately in `docker logs`.
ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1

WORKDIR /app

# Dependencies are copied first so this layer stays cached while only the
# source code changes.
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home --shell /bin/bash appuser \
    && chown -R appuser:appuser /app
USER appuser

EXPOSE 8000

# --reload is omitted on purpose: there is no live source tree to watch.
CMD ["uvicorn", "server:app", "--host", "0.0.0.0", "--port", "8000"]
