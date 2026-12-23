"""PasswordHasher: the PHC string the three ports share."""

import pytest

from shieldon.panel.auth.password_hasher import PasswordHasher

VECTOR = (
    "$pbkdf2-sha256$i=600000$AAECAwQFBgcICQoLDA0ODw$7xdxRO7JQgy8EJPSqLNEqSvFBtDU7JwCjdGfgyTYweY"
)
PASSWORD = "correct horse battery staple"  # noqa: S105 -- the test vector


def test_gives_the_shared_test_vector() -> None:
    hasher = PasswordHasher()

    assert hasher.iterations == PasswordHasher.DEFAULT_ITERATIONS == 600_000
    assert hasher.hash(PASSWORD, bytes(range(16))) == VECTOR


def test_checks_the_shared_test_vector_in_constant_time() -> None:
    hasher = PasswordHasher(iterations=1000)

    assert hasher.verify(PASSWORD, VECTOR)
    assert not hasher.verify("correct horse battery stapler", VECTOR)


def test_salts_every_hash_anew() -> None:
    hasher = PasswordHasher(iterations=1000)
    first, second = hasher.hash(PASSWORD), hasher.hash(PASSWORD)

    assert first != second
    assert first.startswith("$pbkdf2-sha256$i=1000$")
    assert hasher.verify(PASSWORD, first)
    assert hasher.verify(PASSWORD, second)


def test_reads_the_count_from_the_hash() -> None:
    old = PasswordHasher(iterations=1000).hash(PASSWORD)
    current = PasswordHasher(iterations=2000)

    assert current.verify(PASSWORD, old)
    assert current.needs_rehash(old)
    assert not current.needs_rehash(current.hash(PASSWORD))


def test_never_rehashes_a_hash_with_a_higher_count() -> None:
    stronger = PasswordHasher(iterations=2000).hash(PASSWORD)
    weaker = PasswordHasher(iterations=1000)

    assert weaker.verify(PASSWORD, stronger)
    assert not weaker.needs_rehash(stronger)


@pytest.mark.parametrize(
    "hashed",
    [
        "",
        "plain text",
        "$2y$12$abcdefghijklmnopqrstuuvwxyzABCDEFGHIJKLMNOPQRSTUVWX",
        "$pbkdf2-sha256$i=0$AAECAwQFBgcICQoLDA0ODw$7xdxRO7JQgy8EJPSqLNEqSvFBtDU7JwCjdGfgyTYweY",
        "$pbkdf2-sha256$i=600000$AAECAwQFBgcICQoLDA0ODw==$7xdxRO7JQgy8EJPSqLNEqSvFBtDU7JwCjdGfgyTYweY",
        "$pbkdf2-sha256$i=600000$AAECAwQFBgcICQoLDA0O$7xdxRO7JQgy8EJPSqLNEqSvFBtDU7JwCjdGfgyTYweY",
        "$pbkdf2-sha256$i=600000$AAECAwQFBgcICQoLDA0ODw$7xdxRO7JQgy8EJPSqLNEqSvFBtDU7JwCjdGfgyTYwe",
        "$pbkdf2-sha256$i=600000$AAECAwQFBgcICQoLDA0ODw$7xdxRO7JQgy8EJPSqLNEqSvFBtDU7JwCjdGfgyTYweY\n",
        "$pbkdf2-sha512$i=600000$AAECAwQFBgcICQoLDA0ODw$7xdxRO7JQgy8EJPSqLNEqSvFBtDU7JwCjdGfgyTYweY",
    ],
)
def test_refuses_what_is_not_such_a_hash(hashed: str) -> None:
    hasher = PasswordHasher(iterations=1000)

    assert not hasher.verify(PASSWORD, hashed)
    assert hasher.needs_rehash(hashed)


def test_refuses_a_count_too_slow_to_check() -> None:
    hashed = VECTOR.replace("i=600000", "i=999999999")

    assert not PasswordHasher(iterations=1000).verify(PASSWORD, hashed)


@pytest.mark.parametrize("iterations", [0, -1, 10_000_001, True])
def test_refuses_a_count_out_of_range(iterations: int) -> None:
    with pytest.raises(ValueError, match=r"^iterations must be between 1 and 10000000"):
        PasswordHasher(iterations)


def test_refuses_a_salt_of_another_length() -> None:
    with pytest.raises(ValueError, match=r"^A salt has 16 bytes, 8 given"):
        PasswordHasher(iterations=1000).hash(PASSWORD, bytes(8))
