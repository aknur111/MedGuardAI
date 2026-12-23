"""Refuses to drop a database that is not a dedicated test database."""

from sqlalchemy.engine import make_url


class UnsafeTestDatabase(Exception):
    pass


def check_test_database(test_url: str, development_url: str = "") -> None:
    """The tests drop and recreate the database named by TEST_DATABASE_URL.

    It must be named with the suffix `_test` and must not be the development database.
    """
    target = make_url(test_url)
    if not (target.database or "").endswith("_test"):
        raise UnsafeTestDatabase(
            f"TEST_DATABASE_URL names '{target.database}'. The tests drop this database, "
            "so its name must end with _test, for example medguard_test."
        )
    if development_url:
        development = make_url(development_url)
        same = (target.host, target.port, target.database) == (
            development.host,
            development.port,
            development.database,
        )
        if same:
            raise UnsafeTestDatabase("TEST_DATABASE_URL is the same as DATABASE_URL")
