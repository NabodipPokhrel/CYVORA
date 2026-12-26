import os

# Always isolated from local user data and production configuration.
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["APP_ENV"] = "test"
os.environ["ALLOWED_HOSTS"] = "testserver,localhost"
os.environ["SESSION_HOURS"] = "8"

import pytest
from app.database import Base, engine
from app import models
from app.security import rate_limiter


@pytest.fixture(autouse=True)
def clean_test_database():
    Base.metadata.drop_all(engine)
    rate_limiter.reset()
    yield
