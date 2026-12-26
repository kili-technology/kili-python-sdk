"""Base class of the namespaces of the domain API."""

import functools
import types
import uuid
from collections.abc import Callable
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any, NoReturn, Optional

from typing_extensions import deprecated

from kili.domain_api.graphql.api import GraphQLApi
from kili.domain_api.namespace_utils import get_available_methods
from kili.utils.logcontext import LogContext

if TYPE_CHECKING:
    from kili.client_domain import Kili


def _named_in_requests(method: Callable[..., Any]) -> Callable[..., Any]:
    """Make the requests of a call carry its name, `assets.list`, its time and an id of its own."""

    @functools.wraps(method)
    def wrapper(self: "DomainNamespace", *args: Any, **kwargs: Any) -> Any:
        context = LogContext()
        # pylint: disable-next=protected-access
        context["kili-client-method-name"] = f"{self._domain_name}.{method.__name__}"
        context["kili-client-call-time"] = (
            datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
        )
        context["kili-client-call-uuid"] = str(uuid.uuid4())
        return method(self, *args, **kwargs)

    return wrapper


class DomainNamespace:
    """A group of methods of the client on one kind of object: `kili.assets`, `kili.labels`...

    It keeps its client: `Kili(...).assets.count(project_id)` works on a client nothing else
    holds.
    """

    __slots__ = ("_client", "_domain_name")

    def __init_subclass__(cls, **kwargs: Any) -> None:
        """Name every public method of a namespace in the requests it sends."""
        super().__init_subclass__(**kwargs)
        for name, member in list(vars(cls).items()):
            if isinstance(member, types.FunctionType) and not name.startswith("_"):
                setattr(cls, name, _named_in_requests(member))

    def __init__(self, client: "Kili", domain_name: Optional[str] = None) -> None:
        """Initialize the namespace.

        Args:
            client: the client the namespace belongs to.
            domain_name: name of the namespace, for messages.
        """
        self._client: "Kili" = client
        self._domain_name = domain_name or self.__class__.__name__.lower()

    @property
    def _api(self) -> GraphQLApi:
        """The typed access to the Kili API."""
        return self._client.graphql

    def _disable_tqdm(self, disable_tqdm: Optional[bool]) -> Optional[bool]:
        """Whether to hide a progress bar: the call's choice, else the client's."""
        return self._client.disable_tqdm if disable_tqdm is None else disable_tqdm

    @deprecated("A namespace is not a callable method: use one of its methods instead.")
    def __call__(self, *args: Any, **kwargs: Any) -> NoReturn:
        """Tell a caller of `kili.assets(...)`, the legacy way, which methods the namespace has."""
        methods = ", ".join(
            f"kili.{self._domain_name}.{method}()" for method in get_available_methods(self)
        )
        raise TypeError(
            f"'{self._domain_name}' is a namespace, not a callable method. "
            f"The legacy API 'kili.{self._domain_name}(...)' has been replaced with the domain API.\n"
            f"Available methods: {methods}"
        )

    def __repr__(self) -> str:
        """Return a string representation of the namespace."""
        return (
            f"{self.__class__.__name__}(client={self._client.__class__.__name__},"
            f" domain='{self._domain_name}')"
        )
