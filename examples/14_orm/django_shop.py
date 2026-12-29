"""The books of the shop for Django, without a Django project. Tried with Django 6.1.4.

    from django_shop import Product

Every statement is printed, as watch.py does it for SQLAlchemy.
"""

import os

import django
from django.conf import settings
from psycopg.conninfo import conninfo_to_dict
from watch import say

place = conninfo_to_dict(os.environ["DATABASE_URL"])
settings.configure(
    DATABASES={
        "default": {
            "ENGINE": "django.db.backends.postgresql",
            "HOST": place["host"],
            "USER": place["user"],
            "NAME": place["dbname"],
        }
    },
)
django.setup()

from django.db import connection, models


class Product(models.Model):
    product_id = models.IntegerField(primary_key=True)
    title = models.CharField(max_length=200)
    price_cents = models.IntegerField()
    stock = models.IntegerField()

    class Meta:
        app_label = "shop"
        db_table = "products"


def printer(execute, statement, values, many, context):
    result = execute(statement, values, many, context)
    say(context["cursor"].mogrify(statement, values))
    return result


connection.execute_wrappers.append(printer)
