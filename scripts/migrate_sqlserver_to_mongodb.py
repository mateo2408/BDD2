import argparse
import json
import os
import sys
from datetime import date, datetime, time
from pathlib import Path
from typing import NamedTuple

import pyodbc
from dotenv import load_dotenv
from pymongo import ReplaceOne


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / '.env')

from database import db_config


class TableMigration(NamedTuple):
    sql_table: str
    collection: str
    primary_key: tuple[str, ...]
    optional: bool = False


TABLES = (
    TableMigration('[dbo].[Parroquía]', 'parroquias', ('ID_Parroquin',)),
    TableMigration('[dbo].[FeBautismo]', 'fe_bautismos', ('ID_Bautismo',)),
    TableMigration('[dbo].[Catequista]', 'catequistas', ('ID_Catequista',)),
    TableMigration('[dbo].[Catequizando]', 'catequizandos', ('ID_Catequizando',)),
    TableMigration(
        '[dbo].[GrupoCatequesis]',
        'grupos_catequesis',
        ('ID_Grupo', 'Parroquía_ID_Parroquin'),
    ),
    TableMigration('[dbo].[NivelCatequesis]', 'niveles_catequesis', ('ID_Nivel',)),
    TableMigration('[dbo].[Incripción]', 'inscripciones', ('ID_Inscripción',)),
    TableMigration(
        '[dbo].[Certificado]',
        'certificados',
        ('ID_Certificado', 'Parroquía_ID_Parroquin', 'NivelCatequesis_ID_Nivel'),
    ),
    TableMigration('[dbo].[Sacramento]', 'sacramentos', ('ID_Sacramento',)),
    TableMigration('[dbo].[app_users]', 'app_users', ('id',), optional=True),
)


def load_sqlserver_connection_string():
    connection_string = os.environ.get('SQLSERVER_CONNECTION_STRING')
    if connection_string:
        return connection_string

    config_path = PROJECT_ROOT / 'Conecction.json'
    if not config_path.exists():
        raise RuntimeError(
            'Configure SQLSERVER_CONNECTION_STRING o mantenga Conecction.json local '
            'para leer la base SQL de origen.'
        )

    with config_path.open(encoding='utf-8') as config_file:
        config = json.load(config_file)

    if config.get('connection_string'):
        return config['connection_string']

    required = ('driver', 'server', 'database', 'username', 'password')
    missing = [key for key in required if not config.get(key)]
    if missing:
        raise RuntimeError(
            'Faltan campos de conexión SQL en Conecction.json: ' + ', '.join(missing)
        )

    return (
        f"DRIVER={{{config['driver']}}};"
        f"SERVER={config['server']};"
        f"DATABASE={config['database']};"
        f"UID={config['username']};"
        f"PWD={config['password']};"
        "Encrypt=yes;TrustServerCertificate=yes;"
    )


def to_bson_value(value):
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime.combine(value, time.min)
    return value


def document_from_row(column_names, row, primary_key):
    document = {
        column: to_bson_value(row[index])
        for index, column in enumerate(column_names)
    }
    key_values = {field: document[field] for field in primary_key}
    document['_id'] = key_values[primary_key[0]] if len(primary_key) == 1 else key_values
    return document


def migrate_table(sql_cursor, mongo_database, table, apply_changes, batch_size=500):
    if table.optional:
        sql_cursor.execute("SELECT OBJECT_ID(N'dbo.app_users', N'U')")
        if sql_cursor.fetchone()[0] is None:
            return 0

    sql_cursor.execute(f'SELECT * FROM {table.sql_table}')
    column_names = [description[0] for description in sql_cursor.description]
    collection = mongo_database[table.collection]
    operations = []
    row_count = 0

    for row in sql_cursor:
        document = document_from_row(column_names, row, table.primary_key)
        row_count += 1

        if apply_changes:
            operations.append(
                ReplaceOne({'_id': document['_id']}, document, upsert=True)
            )
            if len(operations) >= batch_size:
                collection.bulk_write(operations, ordered=False)
                operations.clear()

    if apply_changes and operations:
        collection.bulk_write(operations, ordered=False)

    return row_count


def main():
    parser = argparse.ArgumentParser(
        description='Copia las tablas de Catequesis de SQL Server a MongoDB Atlas.'
    )
    parser.add_argument(
        '--apply',
        action='store_true',
        help='Escribe en Atlas mediante upserts. Sin esta opción solo cuenta filas.',
    )
    args = parser.parse_args()

    sql_connection = None
    try:
        sql_connection = pyodbc.connect(load_sqlserver_connection_string())
        sql_cursor = sql_connection.cursor()

        if args.apply:
            db_config.ping()
            db_config.ensure_indexes()

        mode = 'APLICANDO' if args.apply else 'SIMULACIÓN (sin escrituras)'
        print(f'Modo: {mode}')
        for table in TABLES:
            source_count = migrate_table(
                sql_cursor,
                db_config.database,
                table,
                apply_changes=args.apply,
            )
            target_count = db_config.database[table.collection].count_documents({})
            print(
                f'{table.collection}: origen={source_count}, '
                f'destino={target_count}'
            )

        print('Migración terminada. Los registros de origen no fueron modificados.')
    except Exception as error:
        raise SystemExit(f'Falló la migración: {error}') from error
    finally:
        if sql_connection is not None:
            sql_connection.close()
        db_config.client.close()


if __name__ == '__main__':
    main()
