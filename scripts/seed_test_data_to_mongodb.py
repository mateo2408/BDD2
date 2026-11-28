import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

from dotenv import load_dotenv
from pymongo import InsertOne


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SOURCE_FILE = PROJECT_ROOT / 'InsertTestData.sql'
sys.path.insert(0, str(PROJECT_ROOT))
load_dotenv(PROJECT_ROOT / '.env')

from database import db_config


TABLES = {
    'Parroquía': ('parroquias', ('ID_Parroquin',)),
    'FeBautismo': ('fe_bautismos', ('ID_Bautismo',)),
    'Catequista': ('catequistas', ('ID_Catequista',)),
    'Catequizando': ('catequizandos', ('ID_Catequizando',)),
    'GrupoCatequesis': (
        'grupos_catequesis',
        ('ID_Grupo', 'Parroquía_ID_Parroquin'),
    ),
    'NivelCatequesis': ('niveles_catequesis', ('ID_Nivel',)),
    'Incripción': ('inscripciones', ('ID_Inscripción',)),
    'Certificado': (
        'certificados',
        ('ID_Certificado', 'Parroquía_ID_Parroquin', 'NivelCatequesis_ID_Nivel'),
    ),
    'Sacramento': ('sacramentos', ('ID_Sacramento',)),
}

DATE_FIELDS = {
    'FechaBautismo',
    'Fecha_Nacimiento',
    'Fecha_Registro',
    'Ano',
    'Horario',
    'FechaInscripción',
    'Fecha_Emision',
    'Fecha',
}


def parse_value_list(sql_values):
    rows = []
    position = 0
    length = len(sql_values)

    def skip_whitespace(index):
        while index < length and sql_values[index].isspace():
            index += 1
        return index

    while True:
        position = skip_whitespace(position)
        if position >= length or sql_values[position] == ';':
            break
        if sql_values[position] != '(':
            raise ValueError(f'Unexpected SQL syntax near character {position}.')
        position += 1
        row = []

        while True:
            position = skip_whitespace(position)
            if position >= length:
                raise ValueError('Unexpected end of SQL VALUES clause.')

            if sql_values[position] == "'":
                position += 1
                characters = []
                while position < length:
                    if sql_values[position] == "'":
                        if position + 1 < length and sql_values[position + 1] == "'":
                            characters.append("'")
                            position += 2
                            continue
                        position += 1
                        break
                    characters.append(sql_values[position])
                    position += 1
                else:
                    raise ValueError('Unterminated SQL string literal.')
                value = ''.join(characters)
            else:
                start = position
                while position < length and sql_values[position] not in ',)':
                    position += 1
                token = sql_values[start:position].strip()
                if token.upper() == 'NULL':
                    value = None
                elif re.fullmatch(r'-?\d+', token):
                    value = int(token)
                else:
                    raise ValueError(f'Unsupported SQL literal: {token!r}.')

            row.append(value)
            position = skip_whitespace(position)
            if position < length and sql_values[position] == ',':
                position += 1
                continue
            if position < length and sql_values[position] == ')':
                position += 1
                rows.append(row)
                break
            raise ValueError(f'Unexpected SQL syntax near character {position}.')

        position = skip_whitespace(position)
        if position < length and sql_values[position] == ',':
            position += 1
        elif position < length and sql_values[position] != ';':
            raise ValueError(f'Unexpected SQL syntax near character {position}.')

    return rows


def convert_value(column, value):
    if value is None:
        return None
    if column in DATE_FIELDS:
        return datetime.fromisoformat(value)
    if column == 'Aprobado':
        return bool(value)
    return value


def load_seed_documents(sql_text):
    documents_by_collection = {}
    statement_pattern = re.compile(
        r'INSERT\s+INTO\s+([^\s(]+)\s*\((.*?)\)\s*VALUES\s*(.*?);',
        re.IGNORECASE | re.DOTALL,
    )

    for match in statement_pattern.finditer(sql_text):
        table_name = match.group(1).strip('[]')
        if table_name not in TABLES:
            raise ValueError(f'Unexpected table in seed data: {table_name}.')

        columns = [column.strip().strip('[]') for column in match.group(2).split(',')]
        collection_name, primary_key = TABLES[table_name]
        documents = documents_by_collection.setdefault(collection_name, [])

        for values in parse_value_list(match.group(3)):
            if len(values) != len(columns):
                raise ValueError(
                    f'{table_name} row has {len(values)} values for {len(columns)} columns.'
                )
            document = {
                column: convert_value(column, value)
                for column, value in zip(columns, values)
            }
            missing_keys = [key for key in primary_key if key not in document]
            if missing_keys:
                raise ValueError(
                    f'{table_name} row lacks primary key fields: {missing_keys}.'
                )
            document['_id'] = (
                document[primary_key[0]]
                if len(primary_key) == 1
                else {key: document[key] for key in primary_key}
            )
            documents.append(document)

    if not documents_by_collection:
        raise ValueError(f'No seed INSERT statements found in {SOURCE_FILE.name}.')
    return documents_by_collection


def main():
    parser = argparse.ArgumentParser(
        description='Load the project SQL test fixtures into MongoDB Atlas.'
    )
    parser.add_argument(
        '--apply',
        action='store_true',
        help='Insert the fixture documents. Without this flag the command is read-only.',
    )
    args = parser.parse_args()

    try:
        documents_by_collection = load_seed_documents(
            SOURCE_FILE.read_text(encoding='utf-8')
        )
        db_config.ping()
        counts = {
            name: len(documents)
            for name, documents in documents_by_collection.items()
        }
        total_documents = sum(counts.values())
        print(f'Database: {db_config.database.name}')
        print(f'Mode: {"INSERT" if args.apply else "DRY RUN (no writes)"}')
        for collection_name, count in counts.items():
            current_count = db_config.database[collection_name].count_documents({})
            print(f'{collection_name}: fixture={count}, current={current_count}')

        if not args.apply:
            print(f'Total fixture documents ready: {total_documents}')
            return

        populated = [
            name
            for name in documents_by_collection
            if db_config.database[name].count_documents({}) != 0
        ]
        if populated:
            raise RuntimeError(
                'Refusing to insert into non-empty collections: '
                + ', '.join(populated)
                + '. Review existing records before proceeding.'
            )

        for collection_name, documents in documents_by_collection.items():
            if documents:
                db_config.database[collection_name].bulk_write(
                    [InsertOne(document) for document in documents],
                    ordered=True,
                )
        print(f'Inserted {total_documents} fixture documents.')
    finally:
        db_config.client.close()


if __name__ == '__main__':
    main()
