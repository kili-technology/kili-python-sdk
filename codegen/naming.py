"""The Python name of a field of the API."""

import re
import sys

# as ariadne-codegen splits a name: a word, an acronym, a number
_WORDS = re.compile(r"[A-Z]?[a-z]+|[A-Z]+(?=[A-Z][a-z]|\d|\W|_|$)|\d+")


def snake_case(name: str) -> str:
    """Turn camelCase into snake_case, a number staying on the single letter it follows.

    ariadne-codegen makes every number a word of its own, which gives `s_3_bucket_name` for
    `s3BucketName`. Here it gives `s3_bucket_name`, and still `new_password_1`.
    """
    words: list[str] = []
    for word in _WORDS.findall(name):
        if word.isdigit() and words and len(words[-1]) == 1:
            words[-1] += word
        else:
            words.append(word.lower())
    return "_".join(words)


def name_as_python_does() -> None:
    """Make ariadne-codegen name the fields with `snake_case`.

    It has no setting for it: its own function is replaced in each of its modules that uses it.
    """
    for module_name, module in list(sys.modules.items()):
        if module_name.startswith("ariadne_codegen") and hasattr(module, "str_to_snake_case"):
            module.str_to_snake_case = snake_case  # type: ignore[attr-defined]
