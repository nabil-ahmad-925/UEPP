"""A plain database connection for tests that check rows with hand-written SQL."""
import psycopg
from psycopg.rows import dict_row


def sql_connection(services):
    return psycopg.connect(services.settings.database_url, row_factory=dict_row, autocommit=True)
