"""Utility functions for domain namespace introspection."""

import inspect
from functools import cached_property
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from typing import Any


def get_available_methods(instance: "Any") -> list[str]:
    """Get list of public methods for any namespace instance.

    This utility function dynamically discovers all public callable methods
    defined in an instance's class, excluding:
    - Private/protected methods (starting with _)
    - Special methods (like __init__, __call__)
    - Properties and cached_properties
    - What every namespace inherits from its base class

    Args:
        instance: Any namespace instance to inspect

    Returns:
        Sorted list of public method names available on this instance

    Example:
        >>> from kili.domain_api.namespace_utils import get_available_methods
        >>> from kili.client_domain import Kili
        >>> kili = Kili()
        >>> methods = get_available_methods(kili.assets)
        >>> print(methods)  # ['append_to_roles', 'count', 'create', ...]
    """
    methods = []
    target_class = instance.__class__

    for name, member in inspect.getmembers(instance):
        # Skip private/protected methods
        if name.startswith("_"):
            continue

        # Skip if it's a property or cached_property
        try:
            class_attr = inspect.getattr_static(target_class, name, None)
            if isinstance(class_attr, (property, cached_property)):
                continue
        except AttributeError:
            continue

        # the methods of the namespace and of the classes it is made of, not of the base
        defined_by_the_namespace = any(
            name in vars(klass)
            for klass in target_class.__mro__
            if klass.__name__ != "DomainNamespace" and klass is not object
        )
        if callable(member) and defined_by_the_namespace:
            methods.append(name)

    return sorted(methods)
