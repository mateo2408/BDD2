import os

from pymongo import ASCENDING, MongoClient


class DatabaseConfig:
    def __init__(self):
        uri = os.environ.get('MONGODB_URI')
        database_name = os.environ.get('MONGODB_DATABASE', 'catequesis').strip()

        if not uri:
            raise RuntimeError('Configure MONGODB_URI en el entorno.')
        if not database_name:
            raise RuntimeError('Configure un valor válido para MONGODB_DATABASE.')

        self.client = MongoClient(
            uri,
            # Vercel creates separate function instances; keep each instance's pool small.
            maxPoolSize=5,
            minPoolSize=0,
            # Release idle connections between serverless bursts.
            maxIdleTimeMS=15_000,
            connectTimeoutMS=10_000,
            serverSelectionTimeoutMS=5_000,
            # Application operations are short request/response CRUD queries.
            socketTimeoutMS=30_000,
        )
        self.database = self.client[database_name]

    def ping(self):
        self.database.command('ping')

    def ensure_indexes(self):
        self.database['app_users'].create_index(
            [('email', ASCENDING)],
            unique=True,
            name='uq_app_users_email',
        )


db_config = DatabaseConfig()
