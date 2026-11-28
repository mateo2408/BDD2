# Guía Rápida de Inicio - Sistema de Catequesis

## Requisitos

- Python 3.9 o superior
- SQL Server y ODBC Driver 17 o superior
- Acceso a SQL Server para ejecutar los scripts

## Configuración inicial

Desde la carpeta `Proyecto_Final_BDD2`, cree y active un entorno virtual:

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cp Conecction.example.json Conecction.json
```

En Windows PowerShell, use `py -m venv .venv` y `.venv\Scripts\Activate.ps1`.
Edite `.env` y `Conecction.json`: use secretos propios, configure el acceso a SQL Server y establezca `ADMIN_EMAIL` y `ADMIN_PASSWORD` (mínimo 12 caracteres). Genere `FLASK_SECRET_KEY` con:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

Ejecute los scripts SQL con SSMS o `sqlcmd`, en este orden:
1. `CreateDatabase.sql` (elimina y recrea `Catequesis` si ya existe; úselo solo en desarrollo o después de respaldar).
2. `UserCreation.sql`
3. `GrantPermissions.sql`
4. `StoredProcedures.sql`
5. `InsertTestData.sql` (opcional)
6. `Authentication.sql`

Cree la cuenta inicial una vez:

```bash
flask --app app provision-admin
```

## Iniciar y entrar

```bash
python app.py
```

Abra **http://localhost:5001** e inicie sesión con `ADMIN_EMAIL` y `ADMIN_PASSWORD`. La contraseña queda almacenada como hash. Para cerrar sesión, use el botón de navegación.

## 🎯 Funcionalidades Disponibles

### Página Principal (/)
- Vista general del sistema
- Acceso rápido a todas las funciones
- Estadísticas resumidas

### Catequizandos (/catequizandos)
- **Listar**: Ver todos los catequizandos
- **Buscar**: Filtrado en tiempo real
- **Registrar**: /catequizandos/nuevo
- **Editar**: Click en el botón de edición
- **Eliminar**: Click en el botón de eliminar (con confirmación)

### Reportes (/reportes)
- Estadísticas generales
- Estado de pagos
- Visualización de datos

## 🔧 Comandos Útiles

### Detener el servidor
Presionar `CTRL + C` en la terminal

### Ver logs en tiempo real
Los logs aparecen automáticamente en la terminal

### Reinstalar dependencias
```bash
pip install -r requirements.txt
```

### Actualizar la base de datos
Ejecutar los scripts SQL en este orden:
1. CreateDatabase.sql
2. UserCreation.sql
3. GrantPermissions.sql
4. StoredProcedures.sql
5. InsertTestData.sql (opcional)
6. Authentication.sql

## 📊 Datos de Prueba

El sistema incluye datos de prueba precargados:
- 5 Parroquias
- 8 Fe de Bautismo
- 8 Catequistas
- 10 Catequizandos
- 5 Grupos de Catequesis

## 🐛 Solución Rápida de Problemas

### Error: "Address already in use"
```bash
# Matar proceso en puerto 5001
lsof -ti:5001 | xargs kill -9
```

### Error: "No module named 'flask'"
```bash
# Asegurarse de estar en el entorno virtual
source .venv/bin/activate
pip install -r requirements.txt
```

### Error de conexión a la base de datos
1. Verificar que SQL Server esté corriendo
2. Revisar credenciales en `Conecction.json`
3. Verificar que la base de datos "Catequesis" exista

### Página no carga correctamente
1. Limpiar caché del navegador (CTRL + SHIFT + R)
2. Verificar que los archivos CSS/JS se carguen
3. Revisar la consola del navegador para errores

## 📝 Notas Importantes

- **Puerto**: La aplicación corre en el puerto **5001** (cambiar en app.py si es necesario)
- **Debug Mode**: Desactivado por defecto; habilitar solo localmente mediante `FLASK_DEBUG=true` en `.env`
- **Secret Key**: Obligatoria; se configura en `.env`
- **Credenciales**: No subir `.env` ni `Conecction.json` al control de versiones

## 🔒 Seguridad

**Antes de desplegar en producción:**
1. Usar claves y contraseñas fuertes en variables de entorno.
2. Configurar HTTPS y `SESSION_COOKIE_SECURE=true`.
3. Usar un servidor WSGI (Gunicorn o Waitress), no el servidor de desarrollo.

## 📞 Contacto

Para soporte técnico o preguntas, contactar al desarrollador del proyecto.

---

**Última actualización**: Noviembre 2024
**Versión**: 1.0.0
