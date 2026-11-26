from argon2 import PasswordHasher
from medshield.security.auth import check_password, hash_password

def test_password_compatibility():
    password = "Synthetic-Password-123"
    current = hash_password(password)
    existing = PasswordHasher().hash(password)
    assert current.startswith("scrypt$")
    assert check_password(password, current)
    assert check_password(password, existing)
    assert not check_password("wrong", existing)
