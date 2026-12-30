# Vinted Auto en ligne (Railway). Les données (base, photos, clés) sont dans le volume monté sur /data.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends tzdata && rm -rf /var/lib/apt/lists/*
ENV TZ=Europe/Paris \
    PYTHONUNBUFFERED=1 \
    PYTHONUTF8=1 \
    VINTED_AUTO_EN_LIGNE=1 \
    VINTED_AUTO_DONNEES=/data
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Facultatif (zoom centré sur l'article) : un souci d'installation ici ne doit jamais empêcher le site de démarrer
COPY requirements-zoom.txt .
RUN pip install --no-cache-dir -r requirements-zoom.txt || echo "Zoom au milieu : outils facultatifs non installés"
COPY . .
CMD ["python", "-m", "vinted_auto.serveur"]
