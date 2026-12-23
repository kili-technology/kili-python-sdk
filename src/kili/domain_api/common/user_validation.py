"""What the users namespace checks of an email and of a password before it sends them."""

import re

_EMAIL = re.compile(r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$")

MIN_PASSWORD_LENGTH = 8
MAX_PASSWORD_LENGTH = 128
# a password holding fewer distinct characters is a repetition: "aaaaaaa1"
MIN_DISTINCT_CHARACTERS = 3
# "1234", "abcd": that many characters in a row, each following the previous one
SEQUENCE_LENGTH = 4


def check_email(email: str) -> None:
    """Refuse what is not written as an email address.

    Raises:
        ValueError: the email is not of the form `name@domain.tld`.
    """
    if not _EMAIL.match(email):
        raise ValueError(f"Invalid email format: {email}")


def normalized_email(email: str) -> str:
    """The email as Kili stores it: in lower case."""
    return email.lower()


def has_letter_and_number(password: str) -> bool:
    """Whether a password is long enough, and holds a letter and a digit."""
    return (
        len(password) >= MIN_PASSWORD_LENGTH
        and any(character.isalpha() for character in password)
        and any(character.isdigit() for character in password)
    )


def check_new_user_password(password: str) -> None:
    """Refuse a password too simple for a new user.

    Raises:
        ValueError: the password is shorter than 8 characters, or lacks a letter or a digit.
    """
    if not has_letter_and_number(password):
        raise ValueError(
            "Password must be at least 8 characters long and contain at least one letter and one"
            " number"
        )


def _has_simple_sequence(password: str) -> bool:
    """Whether a password holds digits or letters that follow one another: "1234", "abcd"."""
    for start in range(len(password) - SEQUENCE_LENGTH + 1):
        sequence = password[start : start + SEQUENCE_LENGTH]
        if not (sequence.isdigit() or sequence.isalpha()):
            continue
        if all(
            ord(after) == ord(before) + 1
            for before, after in zip(sequence, sequence[1:], strict=False)
        ):
            return True
    return False


def check_password_change(old_password: str, new_password_1: str, new_password_2: str) -> None:
    """Refuse a change of password the API would refuse, or that gives a weak password.

    Raises:
        ValueError: a password is empty, the confirmation differs, or the new password is too
            short, without letter or digit, the current one, too long, or too simple.
    """
    if not old_password:
        raise ValueError("Current password cannot be empty")
    if not new_password_1:
        raise ValueError("New password cannot be empty")
    if not new_password_2:
        raise ValueError("Password confirmation cannot be empty")
    if new_password_1 != new_password_2:
        raise ValueError("New password confirmation does not match")
    if not has_letter_and_number(new_password_1):
        raise ValueError(
            "New password must be at least 8 characters long and contain at least one letter and"
            " one number"
        )
    if old_password == new_password_1:
        raise ValueError("New password must be different from the current password")
    if len(new_password_1) > MAX_PASSWORD_LENGTH:
        raise ValueError("Password cannot be longer than 128 characters")
    if len(set(new_password_1)) < MIN_DISTINCT_CHARACTERS or _has_simple_sequence(new_password_1):
        raise ValueError(
            "Password is too weak. Avoid common patterns like '123456', 'password', or repeated"
            " characters"
        )
