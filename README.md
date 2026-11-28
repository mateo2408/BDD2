# Sistema de Gestión de Catequesis

Aplicación Flask para administrar catequizandos, catequistas, parroquias y reportes. La aplicación usa MongoDB Atlas; SQL Server se necesita únicamente para importar los datos históricos.

## Requisitos

- Python 3.9 o superior.
- Una base de datos MongoDB Atlas y una URI con permiso `readWrite` sobre la base `catequesis`.
- Para importar datos históricos: acceso a la base SQL Server de origen y el driver ODBC correspondiente.
- Para desplegar: una cuenta Vercel conectada al repositorio Git.

## Configuración local

Desde la carpeta del proyecto:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
python -c "import secrets; print(secrets.token_hex(32))"
```

Configure `.env` con:

- `MONGODB_URI`: URI de Atlas. No la agregue al repositorio.
- `MONGODB_DATABASE=catequesis`.
- `FLASK_SECRET_KEY`: el valor aleatorio generado.
- `ADMIN_EMAIL` y `ADMIN_PASSWORD`: cuenta administrativa; use una contraseña única de al menos 12 caracteres.
- `SESSION_COOKIE_SECURE=true` en producción; para desarrollo local puede usar `false`.

Inicialice Atlas y aprovisione el administrador:

```bash
flask --app app init-mongodb
flask --app app provision-admin
```

Inicie la aplicación:

```bash
python app.py
```

Abra `http://localhost:5001`. El modo debug está desactivado por defecto.

## Importar los datos existentes de SQL Server

El importador copia las nueve tablas de dominio y `dbo.app_users`. Preserva las columnas y fechas, conserva las claves de SQL y usa upserts: las filas existentes con el mismo identificador se reemplazan por los valores de SQL Server, las faltantes se insertan y no se eliminan documentos de MongoDB.

1. Haga un respaldo de SQL Server y confirme que la base Atlas destino sea `catequesis`.
2. Instale las dependencias del importador:

   ```bash
   pip install -r requirements.txt -r migration-requirements.txt
   ```

3. Configure `SQLSERVER_CONNECTION_STRING` en el entorno o cree `Conecction.json` local a partir de `Conecction.example.json`. El archivo real está ignorado por Git; no lo comparta ni lo versione.
4. Configure `MONGODB_URI` y `MONGODB_DATABASE=catequesis` en `.env`.
5. Ejecute primero la simulación, que solo lee SQL Server y consulta conteos de Atlas:

   ```bash
   python scripts/migrate_sqlserver_to_mongodb.py
   ```

6. Revise los conteos de todas las colecciones. Solo cuando sean correctos, ejecute la escritura explícita:

   ```bash
   python scripts/migrate_sqlserver_to_mongodb.py --apply
   ```

7. Ejecute `flask --app app init-mongodb` y `flask --app app provision-admin` si corresponde.

La simulación no modifica datos. `--apply` escribe en Atlas; si se vuelve a ejecutar, vuelve a reemplazar los documentos con los mismos identificadores a partir de SQL Server. No se debe ejecutar `CreateDatabase.sql` para esta migración.

### Cuando SQL Server no existe

Si ya no se dispone de SQL Server, `InsertTestData.sql` contiene únicamente los datos de prueba del proyecto, no una copia de registros históricos. Para cargar esos 61 documentos en una base Atlas vacía, primero ejecute el modo de simulación y luego, solo después de revisar los conteos, ejecute:

```bash
python scripts/seed_test_data_to_mongodb.py --apply
```

El comando de carga se niega a insertar si las colecciones destino ya contienen documentos; no elimina datos ni crea usuarios de acceso. Para iniciar sesión, configure `ADMIN_EMAIL` y `ADMIN_PASSWORD` en `.env` y ejecute `flask --app app provision-admin`.

## Desplegar en Vercel

1. Confirme que `app.py`, `requirements.txt`, `templates/` y `public/` están en la raíz seleccionada para el proyecto Vercel.
2. En Vercel, importe el repositorio y seleccione la carpeta `Proyecto_Final_BDD2` como **Root Directory** si el repositorio contiene más de un proyecto.
3. Use la detección automática del runtime Python de Vercel. No configure un comando de build ni una carpeta de salida para este proyecto.
4. En **Settings → Environment Variables**, agregue para Production (y también Preview si la usará):
   - `MONGODB_URI`: URI de Atlas.
   - `MONGODB_DATABASE`: `catequesis`.
   - `FLASK_SECRET_KEY`: clave aleatoria fuerte, distinta de la contraseña del administrador.
   - `ADMIN_EMAIL`.
   - `ADMIN_PASSWORD`.
   - `SESSION_COOKIE_SECURE`: `true`.
5. Asegúrese de que la lista de acceso de red de Atlas permita las conexiones desde el despliegue y que el usuario de la URI tenga solo los permisos necesarios. No incluya credenciales en el repositorio.
6. Despliegue. Verifique `/healthz`, inicie sesión y pruebe las vistas y operaciones CRUD.

Vercel sirve los recursos desde `public/` en su CDN. La carpeta local `static/` se conserva como fuente para desarrollo; los archivos equivalentes dentro de `public/` se usan en producción.

El cliente Mongo reutiliza el pool entre invocaciones cálidas de Vercel con un máximo inicial de 5 conexiones y sin conexiones mínimas. Revise en Atlas las conexiones actuales, latencia y errores bajo carga real antes de ajustar esos valores.

## Pruebas

```bash
python -m unittest discover -s tests
```

Las pruebas usan dobles de prueba y no requieren una conexión real a Atlas.

## Seguridad y credenciales

- `.env` y `Conecction.json` son archivos locales ignorados por Git. No publique sus valores.
- Use un usuario Atlas limitado a la base de esta aplicación.
- Configure HTTPS y `SESSION_COOKIE_SECURE=true` en producción.
- Si una credencial SQL histórica fue publicada o compartida, rótela en SQL Server.
- No ejecute scripts SQL que eliminen/recreen la base durante la importación.
