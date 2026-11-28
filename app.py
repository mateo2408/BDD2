"""
Sistema de Gestión de Catequesis - Aplicación Web Flask
"""
import os
from urllib.parse import urljoin, urlparse

import click
from dotenv import load_dotenv
from flask import Flask, render_template, request, redirect, url_for, flash, jsonify, session
from database import db_config
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

app = Flask(__name__)
app.config.update(
    SECRET_KEY=os.environ.get('FLASK_SECRET_KEY'),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=os.environ.get('SESSION_COOKIE_SECURE', 'false').lower() == 'true',
)

if not app.config['SECRET_KEY']:
    raise RuntimeError('Configure FLASK_SECRET_KEY antes de iniciar la aplicación.')


@app.before_request
def require_login():
    if request.endpoint in {'login', 'static'} or session.get('user_id'):
        return None

    if request.path.startswith('/api/'):
        return jsonify({'error': 'Autenticación requerida'}), 401

    return redirect(url_for('login', next=request.full_path))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('user_id'):
        return redirect(url_for('index'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')

        if email and password:
            with db_config.get_cursor() as cursor:
                cursor.execute(
                    'SELECT id, email, password_hash, is_active FROM app_users WHERE email = ?',
                    (email,),
                )
                user = cursor.fetchone()
        else:
            user = None

        if user and user.is_active and check_password_hash(user.password_hash, password):
            session.clear()
            session['user_id'] = user.id
            session['user_email'] = user.email
            destination = request.form.get('next', '')
            target = urlparse(urljoin(request.host_url, destination))
            if target.scheme in {'http', 'https'} and target.netloc == request.host:
                return redirect(target.path or url_for('index'))
            return redirect(url_for('index'))

        flash('Correo o contraseña incorrectos.', 'error')

    return render_template('login.html', next=request.args.get('next', ''))


@app.route('/logout', methods=['POST'])
def logout():
    session.clear()
    return redirect(url_for('login'))


@app.cli.command('provision-admin')
def provision_admin():
    """Create the initial admin using ADMIN_EMAIL and ADMIN_PASSWORD."""
    email = os.environ.get('ADMIN_EMAIL', '').strip().lower()
    password = os.environ.get('ADMIN_PASSWORD', '')

    if not email or not password:
        raise click.ClickException('Configure ADMIN_EMAIL y ADMIN_PASSWORD.')
    if len(password) < 12:
        raise click.ClickException('ADMIN_PASSWORD debe tener al menos 12 caracteres.')

    with db_config.get_cursor() as cursor:
        cursor.execute('SELECT id, password_hash FROM app_users WHERE email = ?', (email,))
        user = cursor.fetchone()
        if user:
            if not check_password_hash(user.password_hash, password):
                cursor.execute(
                    'UPDATE app_users SET password_hash = ? WHERE id = ?',
                    (generate_password_hash(password, method='pbkdf2:sha256'), user.id),
                )
            click.echo(f'Administrador verificado o actualizado: {email}')
        else:
            cursor.execute(
                'INSERT INTO app_users (email, password_hash, is_active) VALUES (?, ?, 1)',
                (email, generate_password_hash(password, method='pbkdf2:sha256')),
            )
            click.echo(f'Administrador creado: {email}')



# =============================================
# RUTAS PRINCIPALES
# =============================================

@app.route('/')
def index():
    """Página principal"""
    return render_template('index.html')


# =============================================
# RUTAS PARA CATEQUIZANDOS
# =============================================

@app.route('/catequizandos')
def listar_catequizandos():
    """Lista todos los catequizandos"""
    try:
        with db_config.get_cursor() as cursor:
            cursor.execute("{CALL sp_ConsultarCatequizandos}")
            catequizandos = cursor.fetchall()
            
            # Convertir a lista de diccionarios
            catequizandos_list = []
            for row in catequizandos:
                catequizandos_list.append({
                    'ID_Catequizando': row.ID_Catequizando,
                    'Nombre': row.Nombre,
                    'Apellido': row.Apellido,
                    'Cedula': row.Cedula,
                    'Fecha_Nacimiento': row.Fecha_Nacimiento,
                    'Telefono': row.Telefono,
                    'Fecha_Registro': row.Fecha_Registro,
                    'Observaciones': row.Observaciones,
                    'FeBautismo_ID_Bautismo': row.FeBautismo_ID_Bautismo
                })
            
        return render_template('catequizandos/listar.html', catequizandos=catequizandos_list)
    
    except Exception as e:
        print(f'Error en listar_catequizandos: {str(e)}')
        flash(f'Error al consultar catequizandos: {str(e)}', 'error')
        return render_template('catequizandos/listar.html', catequizandos=[])


@app.route('/catequizandos/nuevo', methods=['GET', 'POST'])
def nuevo_catequizando():
    """Formulario para crear nuevo catequizando"""
    if request.method == 'POST':
        try:
            # Obtener datos del formulario
            id_catequizando = request.form['id_catequizando']
            nombre = request.form['nombre']
            apellido = request.form['apellido']
            cedula = request.form['cedula']
            fecha_nac = request.form['fecha_nacimiento']
            telefono = request.form['telefono']
            observaciones = request.form['observaciones']
            opcion_bautismo = request.form['opcion_bautismo']
            
            # Manejar Fe de Bautismo
            if opcion_bautismo == 'nuevo':
                # Crear nuevo FeBautismo
                nuevo_id_bautismo = request.form['nuevo_id_bautismo']
                fecha_bautismo = request.form.get('fecha_bautismo', None)
                parroquia_bautizo = request.form.get('parroquia_bautizo', None)
                padrino = request.form.get('padrino', None)
                madrina = request.form.get('madrina', None)
                
                with db_config.get_cursor() as cursor:
                    cursor.execute(
                        "{CALL sp_InsertarFeBautismo(?, ?, ?, ?, ?)}",
                        (nuevo_id_bautismo, fecha_bautismo, parroquia_bautizo, padrino, madrina)
                    )
                
                id_bautismo = nuevo_id_bautismo
            else:
                # Usar FeBautismo existente
                id_bautismo = request.form['id_bautismo']
            
            # Insertar catequizando en la base de datos
            with db_config.get_cursor() as cursor:
                cursor.execute(
                    "{CALL sp_InsertarCatequizando(?, ?, ?, ?, ?, ?, ?, ?)}",
                    (id_catequizando, nombre, apellido, cedula, fecha_nac, 
                     telefono, observaciones, id_bautismo)
                )
            
            flash('Catequizando registrado exitosamente', 'success')
            return redirect(url_for('listar_catequizandos'))
        
        except Exception as e:
            flash(f'Error al registrar catequizando: {str(e)}', 'error')
    
    # Obtener lista de Fe de Bautismo para el formulario
    try:
        with db_config.get_cursor() as cursor:
            cursor.execute("{CALL sp_ConsultarFeBautismos}")
            febautismos = cursor.fetchall()
            
            febautismos_list = []
            for row in febautismos:
                febautismos_list.append({
                    'ID_Bautismo': row.ID_Bautismo,
                    'ParroquiaBautizo': row.ParroquiaBautizo,
                    'FechaBautismo': row.FechaBautismo
                })
    except Exception:
        febautismos_list = []
    
    return render_template('catequizandos/nuevo.html', febautismos=febautismos_list)


@app.route('/catequizandos/editar/<id>', methods=['GET', 'POST'])
def editar_catequizando(id):
    """Editar un catequizando existente"""
    if request.method == 'POST':
        try:
            telefono = request.form['telefono']
            observaciones = request.form['observaciones']
            
            with db_config.get_cursor() as cursor:
                cursor.execute(
                    "{CALL sp_ActualizarCatequizando(?, ?, ?)}",
                    (id, telefono, observaciones)
                )
            
            flash('Catequizando actualizado exitosamente', 'success')
            return redirect(url_for('listar_catequizandos'))
        
        except Exception as e:
            flash(f'Error al actualizar catequizando: {str(e)}', 'error')
    
    # Obtener datos del catequizando
    try:
        with db_config.get_cursor() as cursor:
            cursor.execute(
                "SELECT * FROM Catequizando WHERE ID_Catequizando = ?",
                (id,)
            )
            row = cursor.fetchone()
            
            if row:
                catequizando = {
                    'ID_Catequizando': row.ID_Catequizando,
                    'Nombre': row.Nombre,
                    'Apellido': row.Apellido,
                    'Cedula': row.Cedula,
                    'Fecha_Nacimiento': row.Fecha_Nacimiento,
                    'Telefono': row.Telefono,
                    'Fecha_Registro': row.Fecha_Registro,
                    'Observaciones': row.Observaciones,
                    'FeBautismo_ID_Bautismo': row.FeBautismo_ID_Bautismo
                }
            else:
                flash('Catequizando no encontrado', 'error')
                return redirect(url_for('listar_catequizandos'))
        
        return render_template('catequizandos/editar.html', catequizando=catequizando)
    
    except Exception as e:
        flash(f'Error al cargar catequizando: {str(e)}', 'error')
        return redirect(url_for('listar_catequizandos'))


@app.route('/catequizandos/eliminar/<id>', methods=['POST'])
def eliminar_catequizando(id):
    """Eliminar un catequizando"""
    try:
        with db_config.get_cursor() as cursor:
            cursor.execute("{CALL sp_EliminarCatequizando(?)}", (id,))
        
        flash('Catequizando eliminado exitosamente', 'success')
    
    except Exception as e:
        flash(f'Error al eliminar catequizando: {str(e)}', 'error')
    
    return redirect(url_for('listar_catequizandos'))


# =============================================
# RUTAS PARA REPORTES Y ESTADÍSTICAS
# =============================================

@app.route('/parroquias')
def listar_parroquias():
    """Lista todas las parroquias"""
    try:
        with db_config.get_cursor() as cursor:
            cursor.execute("{CALL sp_ConsultarParroquias}")
            parroquias = cursor.fetchall()
            
            # Convertir a lista de diccionarios
            parroquias_list = []
            for row in parroquias:
                parroquias_list.append({
                    'ID_Parroquin': row.ID_Parroquin,
                    'Nombre': row.Nombre,
                    'Direccion': row.Direccion,
                    'Telefono': row.Telefono,
                    'Vicaria': row.Vicaria
                })
        
        return render_template('parroquias/listar.html', parroquias=parroquias_list)
    
    except Exception as e:
        print(f'Error en listar_parroquias: {str(e)}')
        flash(f'Error al consultar parroquias: {str(e)}', 'error')
        return render_template('parroquias/listar.html', parroquias=[])


@app.route('/parroquias/nuevo', methods=['GET', 'POST'])
def nueva_parroquia():
    """Formulario para crear nueva parroquia"""
    if request.method == 'POST':
        try:
            # Obtener datos del formulario
            id_parroquin = request.form['id_parroquin']
            nombre = request.form['nombre']
            direccion = request.form['direccion']
            telefono = request.form['telefono']
            vicaria = request.form['vicaria']
            
            # Insertar en la base de datos
            with db_config.get_cursor() as cursor:
                cursor.execute(
                    "{CALL sp_InsertarParroquia(?, ?, ?, ?, ?)}",
                    (id_parroquin, nombre, direccion, telefono, vicaria)
                )
            
            flash('Parroquia registrada exitosamente', 'success')
            return redirect(url_for('listar_parroquias'))
        
        except Exception as e:
            flash(f'Error al registrar parroquia: {str(e)}', 'error')
    
    return render_template('parroquias/nuevo.html')


@app.route('/catequistas')
def listar_catequistas():
    """Lista todos los catequistas"""
    try:
        with db_config.get_cursor() as cursor:
            cursor.execute("{CALL sp_ConsultarCatequistas}")
            catequistas = cursor.fetchall()
            
            # Convertir a lista de diccionarios
            catequistas_list = []
            for row in catequistas:
                catequistas_list.append({
                    'ID_Catequista': row.ID_Catequista,
                    'Nombres': row.Nombres,
                    'Apellidos': row.Apellidos,
                    'Telefono': row.Telefono,
                    'Correo': row.Correo,
                    'Rol': row.Rol,
                    'Parroquia_ID_Parroquin': row.Parroquía_ID_Parroquin
                })
        
        return render_template('catequistas/listar.html', catequistas=catequistas_list)
    
    except Exception as e:
        print(f'Error en listar_catequistas: {str(e)}')
        flash(f'Error al consultar catequistas: {str(e)}', 'error')
        return render_template('catequistas/listar.html', catequistas=[])


@app.route('/catequistas/nuevo', methods=['GET', 'POST'])
def nuevo_catequista():
    """Formulario para crear nuevo catequista"""
    if request.method == 'POST':
        try:
            # Obtener datos del formulario
            id_catequista = request.form['id_catequista']
            nombres = request.form['nombres']
            apellidos = request.form['apellidos']
            telefono = request.form['telefono']
            correo = request.form['correo']
            rol = request.form['rol']
            id_parroquia = request.form['id_parroquia']
            
            # Insertar en la base de datos
            with db_config.get_cursor() as cursor:
                cursor.execute(
                    "{CALL sp_InsertarCatequista(?, ?, ?, ?, ?, ?, ?)}",
                    (id_catequista, nombres, apellidos, telefono, correo, rol, id_parroquia)
                )
            
            flash('Catequista registrado exitosamente', 'success')
            return redirect(url_for('listar_catequistas'))
        
        except Exception as e:
            flash(f'Error al registrar catequista: {str(e)}', 'error')
    
    # Obtener lista de Parroquias para el formulario
    try:
        with db_config.get_cursor() as cursor:
            cursor.execute("{CALL sp_ConsultarParroquias}")
            parroquias = cursor.fetchall()
            
            parroquias_list = []
            for row in parroquias:
                parroquias_list.append({
                    'ID_Parroquin': row.ID_Parroquin,
                    'Nombre': row.Nombre
                })
    except Exception:
        parroquias_list = []
    
    return render_template('catequistas/nuevo.html', parroquias=parroquias_list)


@app.route('/reportes')
def reportes():
    """Página de reportes y estadísticas"""
    try:
        with db_config.get_cursor() as cursor:
            # Total de catequizandos
            cursor.execute("SELECT COUNT(*) as total FROM Catequizando")
            total_catequizandos = cursor.fetchone().total
            
            # Total de catequistas
            cursor.execute("SELECT COUNT(*) as total FROM Catequista")
            total_catequistas = cursor.fetchone().total
            
            # Total de parroquias
            cursor.execute("SELECT COUNT(*) as total FROM Parroquía")
            total_parroquias = cursor.fetchone().total
            
            # Total de inscripciones
            cursor.execute("SELECT COUNT(*) as total FROM Incripción")
            total_inscripciones = cursor.fetchone().total
            
            # Inscripciones por estado de pago
            cursor.execute("""
                SELECT EstadoDePago, COUNT(*) as cantidad
                FROM Incripción
                GROUP BY EstadoDePago
            """)
            estados_pago = cursor.fetchall()
            
            stats = {
                'total_catequizandos': total_catequizandos,
                'total_catequistas': total_catequistas,
                'total_parroquias': total_parroquias,
                'total_inscripciones': total_inscripciones,
                'estados_pago': [{'estado': row.EstadoDePago, 'cantidad': row.cantidad} 
                               for row in estados_pago]
            }
        
        return render_template('reportes.html', stats=stats)
    
    except Exception as e:
        print(f'Error en reportes: {str(e)}')
        flash(f'Error al generar reportes: {str(e)}', 'error')
        stats = {
            'total_catequizandos': 0,
            'total_catequistas': 0,
            'total_parroquias': 0,
            'total_inscripciones': 0,
            'estados_pago': []
        }
        return render_template('reportes.html', stats=stats)


# =============================================
# API ENDPOINTS (opcional para JavaScript)
# =============================================

@app.route('/api/catequizandos')
def api_catequizandos():
    """API para obtener catequizandos en formato JSON"""
    try:
        with db_config.get_cursor() as cursor:
            cursor.execute("{CALL sp_ConsultarCatequizandos}")
            catequizandos = cursor.fetchall()
            
            catequizandos_list = []
            for row in catequizandos:
                catequizandos_list.append({
                    'id': row.ID_Catequizando,
                    'nombre': row.Nombre,
                    'apellido': row.Apellido,
                    'cedula': row.Cedula,
                    'telefono': row.Telefono
                })
        
        return jsonify(catequizandos_list)
    
    except Exception as e:
        return jsonify({'error': str(e)}), 500


# =============================================
# MANEJO DE ERRORES
# =============================================

@app.errorhandler(404)
def page_not_found(e):
    """Página de error 404"""
    return render_template('error.html', error='Página no encontrada'), 404


@app.errorhandler(500)
def internal_error(e):
    """Página de error 500"""
    return render_template('error.html', error='Error interno del servidor'), 500


# =============================================
# PUNTO DE ENTRADA
# =============================================

if __name__ == '__main__':
    app.run(
        debug=os.environ.get('FLASK_DEBUG', 'false').lower() == 'true',
        host='0.0.0.0',
        port=5001,
    )
