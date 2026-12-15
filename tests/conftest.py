import os
import sys
from datetime import date

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import db as dbmod  # noqa: E402
import demo_data  # noqa: E402

TODAY = date(2026, 12, 15)


@pytest.fixture()
def conn(tmp_path):
    c = dbmod.get_db(str(tmp_path / "test.db"))
    yield c
    c.close()


@pytest.fixture()
def demo_conn(conn):
    demo_data.load_demo(conn, TODAY)
    return conn
