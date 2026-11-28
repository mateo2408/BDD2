# Guía rápida

Consulte [README.md](README.md) para el procedimiento completo de configuración, importación de datos y despliegue en Vercel.

## Iniciar localmente

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Configure en `.env` `MONGODB_URI`, `MONGODB_DATABASE=catequesis`, `FLASK_SECRET_KEY`, `ADMIN_EMAIL` y `ADMIN_PASSWORD`. Después ejecute:

```bash
flask --app app init-mongodb
flask --app app provision-admin
python app.py
```

Abra `http://localhost:5001`. Para pasar datos de SQL Server, instale también `migration-requirements.txt` y siga primero el modo de simulación documentado en el README. No ejecute `--apply` hasta verificar sus conteos.
