import pytest
from db_guard import UnsafeTestDatabase, check_test_database

BASE = "postgresql+psycopg://u:p@127.0.0.1:5433/"


@pytest.mark.parametrize("name", ["medguard_test", "x_test", "ci_run_7_test"])
def test_a_dedicated_test_database_is_accepted(name):
    check_test_database(BASE + name, BASE + "medguard")


@pytest.mark.parametrize("name", ["medguard", "postgres", "test_medguard", "medguard_testing", ""])
def test_any_other_database_is_refused(name):
    with pytest.raises(UnsafeTestDatabase, match="_test"):
        check_test_database(BASE + name)


def test_the_development_database_is_refused_even_if_it_ends_in_test():
    with pytest.raises(UnsafeTestDatabase, match="same as DATABASE_URL"):
        check_test_database(BASE + "app_test", BASE + "app_test")


def test_the_same_name_on_another_server_is_not_the_development_database():
    other = "postgresql+psycopg://u:p@127.0.0.1:5439/app_test"

    check_test_database(other, BASE + "app_test")


def test_the_fixture_refuses_before_dropping_anything(monkeypatch):
    import conftest

    monkeypatch.setattr(conftest, "TEST_DATABASE_URL", BASE + "medguard")

    with pytest.raises(pytest.fail.Exception, match="must end with _test"):
        conftest._checked_test_url()
