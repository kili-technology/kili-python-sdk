"""What a namespace module offers to import beside its namespace: filters, results, errors."""

import importlib
import inspect

import pytest

NAMESPACE_MODULES = [
    "assets",
    "exports",
    "issues",
    "labels",
    "organizations",
    "plugins",
    "project_users",
    "project_workflow",
    "projects",
    "questions",
    "storages",
    "tags",
    "users",
]


@pytest.mark.parametrize("name", NAMESPACE_MODULES)
def test_a_namespace_module_exports_names_that_exist(name):
    module = importlib.import_module(f"kili.domain_api.{name}")

    missing = [exported for exported in module.__all__ if not hasattr(module, exported)]

    assert missing == []


@pytest.mark.parametrize("name", NAMESPACE_MODULES)
def test_a_namespace_module_exports_its_default_fields_and_its_own_types(name):
    """The filters, the results and the errors the SDK defines for a namespace come with it."""
    module = importlib.import_module(f"kili.domain_api.{name}")
    expected = set()
    for attribute, value in vars(module).items():
        if attribute.startswith("_"):
            continue
        if attribute.startswith("DEFAULT_") and attribute.endswith("_FIELDS"):
            expected.add(attribute)
        elif inspect.isclass(value) and issubclass(value, BaseException):
            if (value.__module__ or "").startswith("kili.domain_api"):
                expected.add(attribute)

    assert expected - set(module.__all__) == set()
