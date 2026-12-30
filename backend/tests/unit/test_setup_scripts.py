import pytest

from scripts.create_env import PLACEHOLDER, create_env_file, fill_template, new_password
from scripts.setup_database import safe_identifier, safe_password


def test_new_password_is_safe_to_use_unquoted():
    password = new_password()
    assert len(password) == 24
    assert password.isalnum() and password[0].isalpha()


def test_each_placeholder_gets_its_own_password():
    first, second = fill_template(f"A={PLACEHOLDER}\nB={PLACEHOLDER}").splitlines()
    assert PLACEHOLDER not in first + second
    assert first[2:] != second[2:]


def test_existing_env_file_is_never_overwritten(tmp_path):
    (tmp_path / ".env.example").write_text("KEY=change-me", encoding="utf-8")
    (tmp_path / ".env").write_text("KEY=mine", encoding="utf-8")
    assert create_env_file(tmp_path) is False
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "KEY=mine"


@pytest.mark.parametrize("name", ["", "1user", "a b", "x; DROP USER y", 'a"b', "user-name"])
def test_unsafe_user_names_are_rejected(name):
    with pytest.raises(ValueError):
        safe_identifier(name)


@pytest.mark.parametrize("password", ["", 'a"b', "a\nb"])
def test_unsafe_passwords_are_rejected(password):
    with pytest.raises(ValueError):
        safe_password(password)
