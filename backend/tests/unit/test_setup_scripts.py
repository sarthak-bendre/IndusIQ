import pytest

from scripts.create_env import create_env_file, fill_template, new_password
from scripts.setup_database import safe_identifier, safe_password


def test_new_password_is_safe_to_use_unquoted():
    password = new_password()
    assert len(password) == 24
    assert password.isalnum() and password[0].isalpha()


def test_each_placeholder_gets_its_own_password():
    first, second, key = fill_template("A=change-me\nB=change-me\nC=change-me-long").splitlines()
    assert "change-me" not in first + second + key
    assert first[2:] != second[2:]
    assert (len(first[2:]), len(key[2:])) == (24, 64)


def test_existing_env_values_are_never_overwritten(tmp_path):
    (tmp_path / ".env.example").write_text("KEY=change-me", encoding="utf-8")
    (tmp_path / ".env").write_text("KEY=mine", encoding="utf-8")
    assert create_env_file(tmp_path) == "Kept existing"
    assert (tmp_path / ".env").read_text(encoding="utf-8") == "KEY=mine"


def test_settings_added_to_the_template_later_are_added_to_the_file(tmp_path):
    (tmp_path / ".env.example").write_text("# Note\nOLD=change-me\n\nNEW=change-me-long\n", encoding="utf-8")
    (tmp_path / ".env").write_text("OLD=mine", encoding="utf-8")
    assert create_env_file(tmp_path) == "Added NEW to"
    old, new = (tmp_path / ".env").read_text(encoding="utf-8").splitlines()
    assert old == "OLD=mine"
    assert len(new.removeprefix("NEW=")) == 64


@pytest.mark.parametrize("name", ["", "1user", "a b", "x; DROP USER y", 'a"b', "user-name"])
def test_unsafe_user_names_are_rejected(name):
    with pytest.raises(ValueError):
        safe_identifier(name)


@pytest.mark.parametrize("password", ["", 'a"b', "a\nb"])
def test_unsafe_passwords_are_rejected(password):
    with pytest.raises(ValueError):
        safe_password(password)
