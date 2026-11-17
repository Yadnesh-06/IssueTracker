from app.core.security import hash_password, verify_password


def test_password_is_hashed():
    password = "Password123"

    hashed_password = hash_password(password)

    assert hashed_password != password
    assert hashed_password.startswith("$argon2id$")


def test_correct_password_verifies():
    password = "Password123"

    hashed_password = hash_password(password)

    assert verify_password(password, hashed_password) is True


def test_incorrect_password_does_not_verify():
    hashed_password = hash_password("Password123")

    assert verify_password("WrongPassword123", hashed_password) is False


def test_password_hashes_are_salted():
    password = "Password123"

    first_hash = hash_password(password)
    second_hash = hash_password(password)

    assert first_hash != second_hash

    assert verify_password(password, first_hash) is True
    assert verify_password(password, second_hash) is True


def test_invalid_hash_returns_false():
    assert verify_password("Password123", "not-a-valid-hash") is False
