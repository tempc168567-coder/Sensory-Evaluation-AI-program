"""Override autouse DB fixtures so unit tests run without a live database."""
import pytest


@pytest.fixture(scope="session", autouse=True)
def seed_db():
    return


@pytest.fixture(autouse=True)
def clean_studies():
    return
