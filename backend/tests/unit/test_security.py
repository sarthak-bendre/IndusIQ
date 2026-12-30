from app.core import security


def test_a_password_is_stored_as_a_salted_argon2_hash():
    first, second = (security.hash_password("correct horse battery") for _ in range(2))
    assert first.startswith("$argon2id$")
    assert first != second, "the same password must not give the same hash twice"
    assert security.verify_password("correct horse battery", first)
    assert not security.verify_password("Correct horse battery", first)


def test_an_unknown_user_never_matches_but_costs_the_same_work(monkeypatch):
    checked = []
    real = security._hasher
    monkeypatch.setattr(
        security, "_hasher", type("Spy", (), {"verify": lambda _, *args: checked.append(args) or real.verify(*args)})()
    )
    assert not security.verify_password("anything", None)
    assert len(checked) == 1


def test_an_access_token_works_until_it_expires(make_settings):
    settings = make_settings()
    assert security.read_access_token(security.create_access_token(7, settings), settings) == 7
    expired = security.create_access_token(7, make_settings(access_token_minutes=-1))
    assert security.read_access_token(expired, settings) is None


def test_a_token_signed_with_another_secret_is_refused(make_settings):
    token = security.create_access_token(7, make_settings(jwt_secret="y" * 32))
    assert security.read_access_token(token, make_settings()) is None


def test_refresh_tokens_are_long_and_never_repeat():
    tokens = {security.new_refresh_token() for _ in range(100)}
    assert len(tokens) == 100
    assert min(map(len, tokens)) >= 43  # 32 random bytes
