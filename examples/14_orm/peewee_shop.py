"""The books of the shop for Peewee. Tried with Peewee 4.5.5.

    from peewee_shop import Product

Every statement is printed, as watch.py does it for SQLAlchemy.
"""

import os

from peewee import CharField, IntegerField, Model, PostgresqlDatabase
from psycopg import ClientCursor
from watch import say


class Printing(PostgresqlDatabase):
    def execute_sql(self, statement, values=None):
        say(ClientCursor(self.connection()).mogrify(statement, values))
        return super().execute_sql(statement, values)


class Product(Model):
    product_id = IntegerField(primary_key=True)
    title = CharField(200)
    price_cents = IntegerField()
    stock = IntegerField()

    class Meta:
        table_name = "products"
        database = Printing(os.environ["DATABASE_URL"], prefer_psycopg3=True)
