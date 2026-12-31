import pytest

from scripts.check_packages import installed, problems, question

PACKAGES = [("fastapi", "0.170.4"), ("pip", "24.3.1")]


def test_every_installed_package_is_asked_about():
    names = {name.lower() for name, _ in installed()}
    assert {"fastapi", "sqlalchemy", "oracledb"} <= names
    assert question(PACKAGES)["queries"][1] == {
        "package": {"ecosystem": "PyPI", "name": "pip"},
        "version": "24.3.1",
    }


def test_only_packages_with_holes_are_named():
    answer = {"results": [{}, {"vulns": [{"id": "PYSEC-1"}, {"id": "PYSEC-2"}]}]}
    assert problems(PACKAGES, answer) == ["pip 24.3.1: PYSEC-1, PYSEC-2"]
    assert problems(PACKAGES, {"results": [{}, {}]}) == []


def test_a_short_answer_is_not_taken_for_good_news():
    with pytest.raises(ValueError):
        problems(PACKAGES, {"results": [{}]})
