"""Utilidad de consola para operaciones CRUD sobre MongoDB Atlas."""
from datetime import datetime, timezone

from dotenv import load_dotenv

load_dotenv()

from database import db_config


ENTITIES = {
    '1': {
        'name': 'Catequizando',
        'collection': 'catequizandos',
        'id_field': 'ID_Catequizando',
        'insert_fields': (
            ('Nombre', 'Nombre'),
            ('Apellido', 'Apellido'),
            ('Cedula', 'Cédula'),
            ('Fecha_Nacimiento', 'Fecha de nacimiento (YYYY-MM-DD)'),
            ('Telefono', 'Teléfono'),
            ('Observaciones', 'Observaciones'),
            ('FeBautismo_ID_Bautismo', 'ID Fe de Bautismo'),
        ),
        'update_fields': (
            ('Telefono', 'Nuevo teléfono'),
            ('Observaciones', 'Nuevas observaciones'),
        ),
        'references': (('fe_bautismos', 'FeBautismo_ID_Bautismo'),),
        'dependents': (('inscripciones', 'Catequizando_ID_Catequizando'),),
    },
    '2': {
        'name': 'Catequista',
        'collection': 'catequistas',
        'id_field': 'ID_Catequista',
        'insert_fields': (
            ('Nombres', 'Nombres'),
            ('Apellidos', 'Apellidos'),
            ('Telefono', 'Teléfono'),
            ('Correo', 'Correo'),
            ('Rol', 'Rol'),
            ('Parroquía_ID_Parroquin', 'ID Parroquia'),
        ),
        'update_fields': (
            ('Correo', 'Nuevo correo'),
            ('Telefono', 'Nuevo teléfono'),
        ),
        'references': (('parroquias', 'Parroquía_ID_Parroquin'),),
        'dependents': (('grupos_catequesis', 'Catequista_ID_Catequista'),),
    },
    '3': {
        'name': 'Parroquia',
        'collection': 'parroquias',
        'id_field': 'ID_Parroquin',
        'insert_fields': (
            ('Nombre', 'Nombre'),
            ('Direccion', 'Dirección'),
            ('Telefono', 'Teléfono'),
            ('Vicaria', 'Vicaría'),
        ),
        'update_fields': (
            ('Direccion', 'Nueva dirección'),
            ('Telefono', 'Nuevo teléfono'),
        ),
        'references': (),
        'dependents': (
            ('catequistas', 'Parroquía_ID_Parroquin'),
            ('grupos_catequesis', 'Parroquía_ID_Parroquin'),
        ),
    },
    '4': {
        'name': 'Nivel de Catequesis',
        'collection': 'niveles_catequesis',
        'id_field': 'ID_Nivel',
        'insert_fields': (('NombreNivel', 'Nombre del nivel'),),
        'update_fields': (('NombreNivel', 'Nuevo nombre del nivel'),),
        'references': (),
        'dependents': (('certificados', 'NivelCatequesis_ID_Nivel'),),
    },
    '5': {
        'name': 'Fe de Bautismo',
        'collection': 'fe_bautismos',
        'id_field': 'ID_Bautismo',
        'insert_fields': (
            ('FechaBautismo', 'Fecha de bautismo (YYYY-MM-DD)'),
            ('ParroquiaBautizo', 'Parroquia de bautizo'),
            ('Padrino', 'Padrino'),
            ('Madrina', 'Madrina'),
        ),
        'update_fields': (('ParroquiaBautizo', 'Nueva parroquia de bautizo'),),
        'references': (),
        'dependents': (('catequizandos', 'FeBautismo_ID_Bautismo'),),
    },
}


class GestorCatequesis:
    def _collection(self, entity):
        return db_config.database[entity['collection']]

    @staticmethod
    def _value(field, prompt):
        value = input(f'{prompt}: ').strip()
        if field in {'Fecha_Nacimiento', 'FechaBautismo'} and value:
            return datetime.strptime(value, '%Y-%m-%d')
        return value or None

    def menu_tablas(self):
        while True:
            print('\nSISTEMA DE GESTIÓN - MONGODB ATLAS')
            for key, entity in ENTITIES.items():
                print(f'  {key}. {entity["name"]}')
            print('  6. Salir')
            option = input('Seleccione una opción: ').strip()

            if option == '6':
                return
            if option not in ENTITIES:
                print('Opción no válida.')
                continue

            self.menu_crud(ENTITIES[option])

    def menu_crud(self, entity):
        while True:
            print(f'\nGESTIÓN DE {entity["name"].upper()}')
            print('  1. Crear')
            print('  2. Consultar')
            print('  3. Actualizar')
            print('  4. Eliminar')
            print('  5. Volver')
            option = input('Seleccione una opción: ').strip()

            if option == '5':
                return
            actions = {
                '1': self.insert,
                '2': self.list,
                '3': self.update,
                '4': self.delete,
            }
            action = actions.get(option)
            if action is None:
                print('Opción no válida.')
                continue
            try:
                action(entity)
            except Exception as error:
                print(f'Error en MongoDB: {error}')

    def insert(self, entity):
        key_field = entity['id_field']
        record_id = input(f'{key_field}: ').strip()
        document = {'_id': record_id, key_field: record_id}
        for field, prompt in entity['insert_fields']:
            document[field] = self._value(field, prompt)

        for collection_name, reference_field in entity['references']:
            if not db_config.database[collection_name].find_one({
                '_id': document[reference_field],
            }):
                raise ValueError(f'No existe el registro relacionado: {reference_field}.')

        if entity['collection'] == 'catequizandos':
            document['Fecha_Registro'] = datetime.now(timezone.utc)

        self._collection(entity).insert_one(document)
        print('Registro creado.')

    def list(self, entity):
        records = self._collection(entity).find().sort(entity['id_field'], 1)
        for record in records:
            values = ', '.join(
                f'{key}={value}'
                for key, value in record.items()
                if key != '_id'
            )
            print(values)

    def update(self, entity):
        record_id = input(f'{entity["id_field"]}: ').strip()
        changes = {
            field: self._value(field, prompt)
            for field, prompt in entity['update_fields']
        }
        result = self._collection(entity).update_one(
            {'_id': record_id},
            {'$set': changes},
        )
        print('Registro actualizado.' if result.matched_count else 'Registro no encontrado.')

    def delete(self, entity):
        record_id = input(f'{entity["id_field"]} a eliminar: ').strip()
        if input('¿Confirmar eliminación? (S/N): ').strip().upper() != 'S':
            print('Operación cancelada.')
            return

        for collection_name, reference_field in entity['dependents']:
            if db_config.database[collection_name].find_one({reference_field: record_id}):
                raise ValueError('No se puede eliminar: hay registros relacionados.')

        result = self._collection(entity).delete_one({'_id': record_id})
        print('Registro eliminado.' if result.deleted_count else 'Registro no encontrado.')


if __name__ == '__main__':
    GestorCatequesis().menu_tablas()
