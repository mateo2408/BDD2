import sys
import unittest
from datetime import date, datetime
from types import ModuleType, SimpleNamespace

sys.modules.setdefault('database', ModuleType('database'))
sys.modules['database'].db_config = SimpleNamespace(database=None, client=None)
sys.modules.setdefault('pyodbc', ModuleType('pyodbc'))

from scripts.migrate_sqlserver_to_mongodb import (
    TableMigration,
    document_from_row,
    migrate_table,
    to_bson_value,
)


class FakeCursor:
    description = [('ID',), ('Fecha',)]

    def __init__(self):
        self.rows = iter([('A-1', date(2025, 1, 2)), ('A-2', None)])

    def execute(self, _query):
        return self

    def __iter__(self):
        return self.rows


class FakeCollection:
    def __init__(self):
        self.batches = []

    def bulk_write(self, operations, ordered):
        self.batches.append((operations, ordered))


class FakeMongoDatabase:
    def __init__(self):
        self.collection = FakeCollection()

    def __getitem__(self, _name):
        return self.collection


class MigrationTests(unittest.TestCase):
    def test_composite_primary_key_and_sql_date_are_preserved(self):
        row_date = date(2025, 1, 2)
        document = document_from_row(
            ('ID_Grupo', 'Parroquía_ID_Parroquin', 'Ano'),
            ('G-1', 'P-1', row_date),
            ('ID_Grupo', 'Parroquía_ID_Parroquin'),
        )

        self.assertEqual(document['_id'], {
            'ID_Grupo': 'G-1',
            'Parroquía_ID_Parroquin': 'P-1',
        })
        self.assertEqual(document['Ano'], datetime(2025, 1, 2))
        self.assertEqual(to_bson_value(None), None)

    def test_default_dry_run_counts_without_writing(self):
        database = FakeMongoDatabase()
        count = migrate_table(
            FakeCursor(),
            database,
            TableMigration('[dbo].[Test]', 'test', ('ID',)),
            apply_changes=False,
        )

        self.assertEqual(count, 2)
        self.assertEqual(database.collection.batches, [])

    def test_apply_batches_records_as_upserts(self):
        database = FakeMongoDatabase()
        count = migrate_table(
            FakeCursor(),
            database,
            TableMigration('[dbo].[Test]', 'test', ('ID',)),
            apply_changes=True,
        )

        self.assertEqual(count, 2)
        self.assertEqual(len(database.collection.batches), 1)
        operations, ordered = database.collection.batches[0]
        self.assertEqual(len(operations), 2)
        self.assertFalse(ordered)


if __name__ == '__main__':
    unittest.main()
