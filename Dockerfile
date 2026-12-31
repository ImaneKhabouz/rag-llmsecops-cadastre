# Étape 1 : dépendances figées et vérifiées par empreinte
FROM python:3.13.18-slim-bookworm AS dependances
WORKDIR /construction
COPY requirements.lock .
RUN python -m venv /venv && /venv/bin/pip install --no-cache-dir --require-hashes -r requirements.lock && /venv/bin/pip uninstall -y pip

# Étape 2 : image finale minimale, sans outil de construction, sans root
FROM python:3.13.18-slim-bookworm
ENV PATH=/venv/bin:$PATH PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 APP_ENV=production DOSSIER_DONNEES=/donnees DOSSIER_ARTEFACTS=/artefacts
RUN groupadd --gid 10001 cadastre && useradd --uid 10001 --gid 10001 --no-create-home --shell /usr/sbin/nologin cadastre \
 && install -d -o 10001 -g 10001 /donnees /artefacts && /usr/local/bin/python -m pip uninstall -y pip
WORKDIR /service
COPY --from=dependances /venv /venv
COPY --chown=root:root app app
COPY --chown=root:root ml/__init__.py ml/donnees.py ml/
COPY --chown=root:root data data
COPY --chown=root:root scripts scripts
COPY --chown=root:root artefacts artefacts-source
USER 10001:10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s CMD ["python", "-c", "import urllib.request as u; u.urlopen(u.Request('http://127.0.0.1:8000/sante', headers={'Host': 'localhost'}), timeout=3)"]
CMD ["uvicorn", "--factory", "app.main:creer", "--host", "0.0.0.0", "--port", "8000", "--no-server-header", "--no-access-log", "--limit-concurrency", "64", "--timeout-keep-alive", "10"]
