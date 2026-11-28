"""
Sistema de Gestión de Catequesis - Aplicación Web Flask
"""
import os
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

import click
from dotenv import load_dotenv
from flask import (
    Flask,
    flash,
    jsonify,
    redirect,
    render_template,
    request,
    send_from_directory,
    session,
    url_for,
)
from werkzeug.security import check_password_hash, generate_password_hash

load_dotenv()

from database import db_config


app = Flask(__name__, static_folder=None)
app.config.update(
    SECRET_KEY=os.environ.get('FLASK_SECRET_KEY'),
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE='Lax',
    SESSION_COOKIE_SECURE=os.environ.get('SESSION_COOKIE_SECURE', 'false').lower() == 'true',
)

if not app.config['SECRET_KEY']:
    raise RuntimeError('Configure FLASK_SECRET_KEY antes de iniciar la aplicación.')


def _collection(name):
    return db_config.database[name]


def _form_date(name):
    value = request.form.get(name, '').strip()
    return datetime.strptime(value, '%Y-%m-%d') if value else None


def _empty_report_stats():
    return {
        'total_catequizandos': 0,
        'total_catequistas': 0,
        'total_parroquias': 0,
        'total_inscripciones': 0,
        'estados_pago': [],
    }


@app.route('/css/<path:filename>')
def serve_css(filename):
    return send_from_directory(os.path.join(app.root_path, 'static', 'css'), filename)


@app.route('/js/<path:filename>')
def serve_js(filename):
    return send_from_directory(os.path.join(app.root_path, 'static', 'js'), filename)


@app.before_request
def require_login():
    if request.endpoint in {'login', 'healthz', 'serve_css', 'serve_js'} or session.get('user_id'):
        return None

    if request.path.startswith('/api/'):
        return jsonify({'error': 'Autenticación requerida'}), 401

    return redirect(url_for('login', next=request.full_path))


@app.route('/healthz')
def healthz():
    db_config.ping()
    return jsonify({'status': 'ok'})


@app.route('/login', methods=['GET', 'POST'])
def login():
    if session.get('user_id'):
        return redirect(url_for('index'))

    if request.method == 'POST':
        email = request.form.get('email', '').strip().lower()
        password = request.form.get('password', '')
        user = _collection('app_users').find_one({'email': email}) if email and password else None

        if (
            user
            and user.get('is_active')
            and user.get('password_hash')
            and check_password_hash(user['password_hash'], password)
        ):
            session.clear()
            session['user_id'] = str(user.get('_id', email))
            session['user_email'] = user['email']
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


@app.cli.command('init-mongodb')
def init_mongodb():
    """Verify Atlas connectivity and create required indexes."""
    db_config.ping()
    db_config.ensure_indexes()
    click.echo(f'Base MongoDB lista: {db_config.database.name}')


@app.cli.command('provision-admin')
def provision_admin():
    """Create or synchronize the initial administrator."""
    email = os.environ.get('ADMIN_EMAIL', '').strip().lower()
    password = os.environ.get('ADMIN_PASSWORD', '')

    if not email or not password:
        raise click.ClickException('Configure ADMIN_EMAIL y ADMIN_PASSWORD.')
    if len(password) < 12:
        raise click.ClickException('ADMIN_PASSWORD debe tener al menos 12 caracteres.')

    users = _collection('app_users')
    db_config.ensure_indexes()
    user = users.find_one({'email': email})
    password_hash = generate_password_hash(password, method='pbkdf2:sha256')

    if user:
        if not check_password_hash(user['password_hash'], password):
            users.update_one({'_id': user['_id']}, {'$set': {'password_hash': password_hash}})
        click.echo(f'Administrador verificado o actualizado: {email}')
        return

    users.insert_one({
        '_id': email,
        'email': email,
        'password_hash': password_hash,
        'is_active': True,
        'created_at': datetime.now(timezone.utc),
    })
    click.echo(f'Administrador creado: {email}')


@app.route('/')
def index():
    return render_template('index.html')


@app.route('/catequizandos')
def listar_catequizandos():
    try:
        catequizandos = list(
            _collection('catequizandos').find().sort('ID_Catequizando', 1)
        )
        return render_template('catequizandos/listar.html', catequizandos=catequizandos)
    except Exception as error:
        app.logger.exception('Error al consultar catequizandos')
        flash(f'Error al consultar catequizandos: {error}', 'error')
        return render_template('catequizandos/listar.html', catequizandos=[])


@app.route('/catequizandos/nuevo', methods=['GET', 'POST'])
def nuevo_catequizando():
    if request.method == 'POST':
        try:
            id_catequizando = request.form['id_catequizando'].strip()
            opcion_bautismo = request.form['opcion_bautismo']
            id_bautismo = (
                request.form['nuevo_id_bautismo'].strip()
                if opcion_bautismo == 'nuevo'
                else request.form['id_bautismo'].strip()
            )
            catequizando = {
                '_id': id_catequizando,
                'ID_Catequizando': id_catequizando,
                'Nombre': request.form['nombre'].strip(),
                'Apellido': request.form['apellido'].strip(),
                'Cedula': request.form['cedula'].strip(),
                'Fecha_Nacimiento': _form_date('fecha_nacimiento'),
                'Telefono': request.form['telefono'].strip(),
                'Fecha_Registro': datetime.now(timezone.utc),
                'Observaciones': request.form.get('observaciones', '').strip(),
                'FeBautismo_ID_Bautismo': id_bautismo,
            }

            with db_config.client.start_session() as mongo_session:
                with mongo_session.start_transaction():
                    if opcion_bautismo == 'nuevo':
                        baptism = {
                            '_id': id_bautismo,
                            'ID_Bautismo': id_bautismo,
                            'FechaBautismo': _form_date('fecha_bautismo'),
                            'ParroquiaBautizo': request.form.get('parroquia_bautizo', '').strip(),
                            'Padrino': request.form.get('padrino', '').strip(),
                            'Madrina': request.form.get('madrina', '').strip(),
                        }
                        _collection('fe_bautismos').insert_one(baptism, session=mongo_session)
                    elif not _collection('fe_bautismos').find_one(
                        {'_id': id_bautismo},
                        session=mongo_session,
                    ):
                        raise ValueError('La Fe de Bautismo seleccionada no existe.')

                    _collection('catequizandos').insert_one(
                        catequizando,
                        session=mongo_session,
                    )

            flash('Catequizando registrado exitosamente', 'success')
            return redirect(url_for('listar_catequizandos'))
        except Exception as error:
            flash(f'Error al registrar catequizando: {error}', 'error')

    febautismos = list(_collection('fe_bautismos').find().sort('ID_Bautismo', 1))
    return render_template(
        'catequizandos/nuevo.html',
        febautismos=febautismos,
        today=datetime.now().strftime('%Y-%m-%d'),
    )


@app.route('/catequizandos/editar/<id>', methods=['GET', 'POST'])
def editar_catequizando(id):
    catequizandos = _collection('catequizandos')

    if request.method == 'POST':
        try:
            result = catequizandos.update_one(
                {'_id': id},
                {'$set': {
                    'Telefono': request.form['telefono'].strip(),
                    'Observaciones': request.form.get('observaciones', '').strip(),
                }},
            )
            if not result.matched_count:
                flash('Catequizando no encontrado', 'error')
                return redirect(url_for('listar_catequizandos'))

            flash('Catequizando actualizado exitosamente', 'success')
            return redirect(url_for('listar_catequizandos'))
        except Exception as error:
            flash(f'Error al actualizar catequizando: {error}', 'error')

    catequizando = catequizandos.find_one({'_id': id})
    if not catequizando:
        flash('Catequizando no encontrado', 'error')
        return redirect(url_for('listar_catequizandos'))

    return render_template('catequizandos/editar.html', catequizando=catequizando)


@app.route('/catequizandos/eliminar/<id>', methods=['POST'])
def eliminar_catequizando(id):
    try:
        if _collection('inscripciones').find_one({
            'Catequizando_ID_Catequizando': id,
        }):
            raise ValueError('No se puede eliminar: el catequizando tiene inscripciones asociadas.')

        _collection('catequizandos').delete_one({'_id': id})
        flash('Catequizando eliminado exitosamente', 'success')
    except Exception as error:
        flash(f'Error al eliminar catequizando: {error}', 'error')

    return redirect(url_for('listar_catequizandos'))


@app.route('/parroquias')
def listar_parroquias():
    try:
        parroquias = list(_collection('parroquias').find().sort('ID_Parroquin', 1))
        return render_template('parroquias/listar.html', parroquias=parroquias)
    except Exception as error:
        app.logger.exception('Error al consultar parroquias')
        flash(f'Error al consultar parroquias: {error}', 'error')
        return render_template('parroquias/listar.html', parroquias=[])


@app.route('/parroquias/nuevo', methods=['GET', 'POST'])
def nueva_parroquia():
    if request.method == 'POST':
        try:
            id_parroquia = request.form['id_parroquin'].strip()
            _collection('parroquias').insert_one({
                '_id': id_parroquia,
                'ID_Parroquin': id_parroquia,
                'Nombre': request.form['nombre'].strip(),
                'Direccion': request.form.get('direccion', '').strip(),
                'Telefono': request.form.get('telefono', '').strip(),
                'Vicaria': request.form.get('vicaria', '').strip(),
            })
            flash('Parroquia registrada exitosamente', 'success')
            return redirect(url_for('listar_parroquias'))
        except Exception as error:
            flash(f'Error al registrar parroquia: {error}', 'error')

    return render_template('parroquias/nuevo.html')


@app.route('/catequistas')
def listar_catequistas():
    try:
        catequistas = [
            {
                **doc,
                'Parroquia_ID_Parroquin': doc.get('Parroquía_ID_Parroquin'),
            }
            for doc in _collection('catequistas').find().sort('ID_Catequista', 1)
        ]
        return render_template('catequistas/listar.html', catequistas=catequistas)
    except Exception as error:
        app.logger.exception('Error al consultar catequistas')
        flash(f'Error al consultar catequistas: {error}', 'error')
        return render_template('catequistas/listar.html', catequistas=[])


@app.route('/catequistas/nuevo', methods=['GET', 'POST'])
def nuevo_catequista():
    if request.method == 'POST':
        try:
            id_parroquia = request.form['id_parroquia'].strip()
            if not _collection('parroquias').find_one({'_id': id_parroquia}):
                raise ValueError('La parroquia seleccionada no existe.')

            id_catequista = request.form['id_catequista'].strip()
            _collection('catequistas').insert_one({
                '_id': id_catequista,
                'ID_Catequista': id_catequista,
                'Nombres': request.form['nombres'].strip(),
                'Apellidos': request.form['apellidos'].strip(),
                'Telefono': request.form.get('telefono', '').strip(),
                'Correo': request.form.get('correo', '').strip(),
                'Rol': request.form['rol'].strip(),
                'Parroquía_ID_Parroquin': id_parroquia,
            })
            flash('Catequista registrado exitosamente', 'success')
            return redirect(url_for('listar_catequistas'))
        except Exception as error:
            flash(f'Error al registrar catequista: {error}', 'error')

    parroquias = list(_collection('parroquias').find().sort('ID_Parroquin', 1))
    return render_template('catequistas/nuevo.html', parroquias=parroquias)


@app.route('/reportes')
def reportes():
    try:
        inscripciones = _collection('inscripciones')
        estados_pago = list(inscripciones.aggregate([
            {'$group': {
                '_id': '$EstadoDePago',
                'cantidad': {'$sum': 1},
            }},
            {'$sort': {'_id': 1}},
        ]))
        stats = {
            'total_catequizandos': _collection('catequizandos').count_documents({}),
            'total_catequistas': _collection('catequistas').count_documents({}),
            'total_parroquias': _collection('parroquias').count_documents({}),
            'total_inscripciones': inscripciones.count_documents({}),
            'estados_pago': [
                {'estado': row['_id'], 'cantidad': row['cantidad']}
                for row in estados_pago
            ],
        }
        return render_template('reportes.html', stats=stats)
    except Exception as error:
        app.logger.exception('Error al generar reportes')
        flash(f'Error al generar reportes: {error}', 'error')
        return render_template('reportes.html', stats=_empty_report_stats())


@app.route('/api/catequizandos')
def api_catequizandos():
    try:
        catequizandos = _collection('catequizandos').find().sort('ID_Catequizando', 1)
        return jsonify([
            {
                'id': doc['ID_Catequizando'],
                'nombre': doc.get('Nombre'),
                'apellido': doc.get('Apellido'),
                'cedula': doc.get('Cedula'),
                'telefono': doc.get('Telefono'),
            }
            for doc in catequizandos
        ])
    except Exception:
        app.logger.exception('Error al consultar la API de catequizandos')
        return jsonify({'error': 'No se pudieron consultar los catequizandos'}), 500


@app.errorhandler(404)
def page_not_found(error):
    return render_template('error.html', error='Página no encontrada'), 404


@app.errorhandler(500)
def internal_error(error):
    return render_template('error.html', error='Error interno del servidor'), 500


if __name__ == '__main__':
    app.run(
        debug=os.environ.get('FLASK_DEBUG', 'false').lower() == 'true',
        host='0.0.0.0',
        port=5001,
    )
