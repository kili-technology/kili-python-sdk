"""Reads the files of a plugin before their upload: what to send, and the events it receives.

The plugin's code is read, never run.
"""

import ast
import io
import logging
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Union
from zipfile import ZipFile

from kili.core.constants import mime_extensions_for_py_scripts
from kili.core.helpers import get_mime_type
from kili.domain_api.graphql.generated.enums import PluginHandlerType

logger = logging.getLogger(__name__)

# The methods of PluginHandler that Kili calls on an action, with the action each one handles
HANDLER_METHODS = {
    "on_submit": PluginHandlerType.onSubmit,
    "on_review": PluginHandlerType.onReview,
    "on_custom_interface_click": PluginHandlerType.onCustomInterfaceClick,
    "on_send_back_to_queue": PluginHandlerType.onSendBackToQueue,
}

DECORATOR_NAME = "on_kili_event"
# the modules a plugin imports the decorator from
DECORATOR_MODULES = ("kili.plugins", "kili.services.plugins.events")
TYPING_MODULES = ("typing", "typing_extensions")
_EXAMPLE = "def on_skip(self, event: AssetSkippedEvent)"


@dataclass(frozen=True)
class PluginSource:
    """The files of a plugin, and how it receives events.

    Attributes:
        path: the folder of the plugin, or its only script.
        scripts: its Python files.
        requirements: its `requirements.txt`, when it has one.
        handler_types: the actions it handles, when it implements `on_submit`, `on_review`...
        event_matcher: the patterns of the events it receives, when it subscribes to events.
    """

    path: Path
    scripts: tuple[Path, ...]
    requirements: Optional[Path]
    handler_types: Optional[list[PluginHandlerType]]
    event_matcher: Optional[list[str]]

    def archive(self) -> bytes:
        """The zip Kili builds the plugin from: a lone script as `main.py`, else the folder."""
        content = io.BytesIO()
        with ZipFile(content, "w") as archive:
            if len(self.scripts) == 1:
                archive.write(self.scripts[0], "main.py")
            else:
                for script in self.scripts:
                    archive.write(script, script.relative_to(self.path).as_posix())
            if self.requirements is not None:
                archive.write(
                    self.requirements, self.requirements.relative_to(self.path).as_posix()
                )
        return content.getvalue()


def read_plugin_source(
    plugin_path: Path, event_matcher: Optional[Sequence[str]] = None
) -> PluginSource:
    """Read a plugin, a folder holding a `main.py` or a single script, and check it can run.

    Args:
        plugin_path: the folder of the plugin, or its script.
        event_matcher: the patterns of the events a plugin overriding `on_event` receives.

    Raises:
        FileNotFoundError: the path is neither a folder nor a file, or the folder has no
            `main.py`.
        ValueError: the script is not a Python file, it has no `PluginHandler` class, the class
            would never be called, or the way it receives events does not go with
            `event_matcher`.
        SyntaxError: a script does not compile.
    """
    if not plugin_path.is_dir() and not plugin_path.is_file():
        raise FileNotFoundError(
            f"The provided path '{plugin_path}' is neither a directory nor a file. The absolute"
            f" path is the following: '{plugin_path.absolute()}'"
        )

    requirements = None
    if plugin_path.is_dir():
        main = plugin_path / "main.py"
        if not main.is_file():
            raise FileNotFoundError(
                f"No main.py file in the provided folder: {plugin_path.absolute()}"
            )
        handler_types, patterns = _read_events(
            main, "PluginHandler class is not present in your main.py file.", event_matcher
        )
        scripts = sorted(plugin_path.glob("**/*.py"))
        if (plugin_path / "requirements.txt").is_file():
            requirements = plugin_path / "requirements.txt"
        else:
            logger.info(
                "No requirements.txt file in the provided folder: %s", plugin_path.absolute()
            )
    else:
        if get_mime_type(plugin_path.as_posix()) not in mime_extensions_for_py_scripts:
            raise ValueError(
                f"Wrong file format. A plugin is a Python file, or a folder holding a main.py:"
                f" {plugin_path} is neither."
            )
        handler_types, patterns = _read_events(
            plugin_path, "PluginHandler class is not present in your plugin file.", event_matcher
        )
        scripts = [plugin_path]

    for script in scripts:
        # a script that does not compile would fail the build, minutes later
        compile(script.read_text(encoding="utf-8"), str(script), "exec")

    return PluginSource(
        path=plugin_path,
        scripts=tuple(scripts),
        requirements=requirements,
        handler_types=handler_types,
        event_matcher=patterns,
    )


def _read_events(
    script: Path, no_plugin_handler_message: str, event_matcher: Optional[Sequence[str]]
) -> tuple[Optional[list[PluginHandlerType]], Optional[list[str]]]:
    """The handler types and the event patterns to register a plugin with.

    A plugin receives events in one way: the methods Kili calls on an action (`on_submit`...),
    methods decorated with `@on_kili_event`, or `on_event` with the `event_matcher` given.
    """
    module = ast.parse(script.read_text(encoding="utf-8"))
    plugin_handler = next(
        (
            node
            for node in module.body
            if isinstance(node, ast.ClassDef) and node.name == "PluginHandler"
        ),
        None,
    )
    if plugin_handler is None:
        raise ValueError(no_plugin_handler_message)
    methods = [child.name for child in plugin_handler.body if isinstance(child, ast.FunctionDef)]
    handler_types = [HANDLER_METHODS[name] for name in methods if name in HANDLER_METHODS]
    has_on_event = "on_event" in methods
    patterns = list(event_matcher) if event_matcher else None

    subscriptions = find_event_subscriptions(module)
    if subscriptions:
        if handler_types:
            raise ValueError(
                "A plugin either implements on_submit, on_review, on_custom_interface_click"
                " and on_send_back_to_queue, or subscribes to events with @on_kili_event:"
                " not both."
            )
        if has_on_event:
            raise ValueError(
                "on_event would stop the events reaching the methods decorated with"
                " @on_kili_event: remove it from PluginHandler."
            )
        if patterns:
            raise ValueError(
                "The events come from the annotations of the @on_kili_event methods:"
                " upload without event_matcher."
            )
        patterns = sorted({pattern for found in subscriptions.values() for pattern in found})
    elif has_on_event:
        if not patterns:
            raise ValueError("Event matcher is required for plugins with on_event method.")
        logger.warning(
            "Overriding on_event is deprecated: decorate methods with @on_kili_event to"
            " receive typed events. on_event now receives the whole event: the fields it"
            " read are under payload['payload']."
        )
    elif not handler_types:
        raise ValueError(
            "PluginHandler has no handler, so the plugin would never run: define on_submit,"
            " on_review, on_custom_interface_click or on_send_back_to_queue, or methods"
            " decorated with @on_kili_event, in the PluginHandler class of the plugin file."
        )

    if handler_types and patterns:
        raise ValueError("Cannot have both handler types and event matcher.")

    return handler_types or None, patterns


def find_event_subscriptions(module: ast.Module) -> dict[str, list[str]]:
    """The patterns each method of PluginHandler decorated with `@on_kili_event` receives.

    They are read from the annotation of the event parameter, which must be made of names
    imported from kili_events.

    Raises:
        ValueError: a decorated method cannot be subscribed: the message says why.
    """
    subscriptions: dict[str, list[str]] = {}
    for node in module.body:
        if not (isinstance(node, ast.ClassDef) and node.name == "PluginHandler"):
            continue
        names = _ImportedNames(module, node.lineno)
        for method in node.body:
            if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
                continue
            for decorator in method.decorator_list:
                target = decorator.func if isinstance(decorator, ast.Call) else decorator
                if ast.unparse(target) not in names.decorators:
                    continue
                subscriptions[method.name] = _subscription(method, decorator, names)
        bases = [ast.unparse(base) for base in node.bases]
        if subscriptions and any(base.split(".")[-1] != "PluginCore" for base in bases):
            logger.warning(
                "PluginHandler inherits from %s: the upload reads the @%s methods of"
                " PluginHandler only, so the events of inherited ones are not sent. Define them"
                " on PluginHandler.",
                ", ".join(bases),
                DECORATOR_NAME,
            )
    return subscriptions


def _subscription(
    method: Union[ast.FunctionDef, ast.AsyncFunctionDef],
    decorator: ast.expr,
    names: "_ImportedNames",
) -> list[str]:
    """The patterns of a method decorated with `@on_kili_event`."""
    if len(method.decorator_list) > 1:
        raise ValueError(
            f"PluginHandler.{method.name}: @{DECORATOR_NAME} is the only decorator of"
            " the method it marks — Kili calls it with the event, nothing else."
        )
    if isinstance(decorator, ast.Call):
        raise ValueError(
            f"PluginHandler.{method.name}: @{DECORATOR_NAME} takes no arguments:"
            f" annotate the event parameter with the events to receive, e.g. `{_EXAMPLE}`."
        )
    if isinstance(method, ast.AsyncFunctionDef):
        raise ValueError(
            f"PluginHandler.{method.name}: @{DECORATOR_NAME} decorates plain methods,"
            " and this one is async: a plugin would never await it."
        )
    try:
        return _method_patterns(method, names)
    except (SyntaxError, ValueError) as error:
        raise ValueError(f"PluginHandler.{method.name}: {error}") from error


def _method_patterns(method: ast.FunctionDef, names: "_ImportedNames") -> list[str]:
    """The patterns of a method, read from the annotation of its event parameter."""
    positional = method.args.posonlyargs + method.args.args
    if len(positional) != 2 or method.args.vararg or method.args.kwarg or method.args.kwonlyargs:
        raise ValueError(f"it takes self and the event, e.g. `{_EXAMPLE}`.")
    annotation = positional[1].annotation
    if annotation is None:
        raise ValueError(
            f"annotate the event parameter with the events to receive, e.g. `{_EXAMPLE}`."
        )
    return list(
        dict.fromkeys(
            pattern for name in names.event_names(annotation) for pattern in _event_patterns(name)
        )
    )


def _is_type_checking(statement: ast.stmt) -> bool:
    """Whether the statement is an `if TYPE_CHECKING:`, whose body never runs."""
    return isinstance(statement, ast.If) and ast.unparse(statement.test) in (
        "TYPE_CHECKING",
        "typing.TYPE_CHECKING",
    )


def _run_before(statements: Sequence[ast.stmt], line: int) -> Iterator[ast.stmt]:
    """The statements that run when the module is imported, up to `line`.

    Those of the module and of its `if`, `try` and `with` blocks, in order — not those of a
    function or a class, nor those under `if TYPE_CHECKING`.
    """
    for statement in statements:
        if statement.lineno >= line:
            return
        yield statement
        if isinstance(statement, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            continue
        blocks: list[ast.stmt] = (
            [] if _is_type_checking(statement) else list(getattr(statement, "body", []))
        )
        blocks += getattr(statement, "orelse", [])
        blocks += getattr(statement, "finalbody", [])
        for handler in getattr(statement, "handlers", []):
            blocks += handler.body
        yield from _run_before(blocks, line)


def _is_events_module(module: Optional[str]) -> bool:
    """kili_events, or one of its modules (`kili_events.AssetSkippedEvent`)."""
    return module == "kili_events" or (module or "").startswith("kili_events.")


class _ImportedNames:
    """What the plugin file binds the decorator, the kili_events names and `Union` to.

    Only what is bound when the class is defined counts: the methods are decorated then, and
    their annotations read.
    """

    def __init__(self, module: ast.Module, class_line: int) -> None:
        self.decorators: set[str] = set()
        self.events: dict[str, str] = {}
        self.event_modules: set[str] = set()
        self.star_events = False
        self.unions: set[str] = set()
        # module-level `Name = <annotation>`, followed when an annotation names it
        self.aliases: dict[str, ast.expr] = {}
        # kili_events names imported only for type checkers, to say why they do not count
        self.type_checking_only: set[str] = set()
        for node in _run_before(module.body, class_line):
            if _is_type_checking(node):
                self.type_checking_only.update(
                    alias.asname or alias.name
                    for child in ast.walk(node)
                    if isinstance(child, ast.ImportFrom) and _is_events_module(child.module)
                    for alias in child.names
                )
            elif isinstance(node, ast.ImportFrom):
                self._read_import_from(node)
            elif isinstance(node, ast.Import):
                self._read_import(node)
            elif isinstance(node, ast.Assign) and len(node.targets) == 1:
                self._read_alias(node.targets[0], node.value)
            elif isinstance(node, ast.AnnAssign) and node.value is not None:
                self._read_alias(node.target, node.value)

    def _read_alias(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Name):
            self.aliases[target.id] = value
            self.events.pop(target.id, None)

    def _read_import_from(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            local_name = alias.asname or alias.name
            if node.module in DECORATOR_MODULES and alias.name in (DECORATOR_NAME, "*"):
                self.decorators.add(DECORATOR_NAME if alias.name == "*" else local_name)
            elif node.module == "kili_events" and alias.name == "*":
                self.star_events = True
            elif node.module == "kili" and alias.name == "plugins":
                self.decorators.add(f"{local_name}.{DECORATOR_NAME}")
            elif _is_events_module(node.module) and alias.name != "*":
                self.events[local_name] = alias.name
                self.aliases.pop(local_name, None)
            elif node.module in TYPING_MODULES and alias.name == "Union":
                self.unions.add(local_name)

    def _read_import(self, node: ast.Import) -> None:
        for alias in node.names:
            local_name = alias.asname or alias.name
            if alias.name in DECORATOR_MODULES:
                self.decorators.add(f"{local_name}.{DECORATOR_NAME}")
            elif alias.name == "kili_events":
                self.event_modules.add(local_name)
            elif alias.name in TYPING_MODULES:
                self.unions.add(f"{local_name}.Union")

    def event_names(
        self, annotation: ast.expr, followed: frozenset[str] = frozenset()
    ) -> list[str]:
        """The kili_events names an annotation is made of, read without running it.

        Raises:
            ValueError: a part of the annotation is no name imported from kili_events.
        """
        parts = self._parts(annotation)
        if parts is not None:
            return [name for part in parts for name in self.event_names(part, followed)]
        if (
            isinstance(annotation, ast.Name)
            and annotation.id in self.aliases
            and annotation.id not in followed
        ):
            return self.event_names(self.aliases[annotation.id], followed | {annotation.id})
        name = self._event_name(annotation)
        if name is None and ast.unparse(annotation) in self.type_checking_only:
            raise ValueError(
                f"'{ast.unparse(annotation)}' is imported under `if TYPE_CHECKING:` only, so it is"
                " not bound when the methods are decorated: import it at the top of the file."
            )
        if name is None:
            raise ValueError(
                f"'{ast.unparse(annotation)}' is not a kili_events name, so the events it stands"
                " for cannot be read from the plugin's code. Annotate the event with models or"
                " families imported from kili_events (AssetSkippedEvent, AssetWorkflowEvent), or"
                " a union of them (AssetWorkflowEvent | LabelWorkflowEvent)."
            )
        return [name]

    def _parts(self, annotation: ast.expr) -> Optional[list[ast.expr]]:
        """What a string annotation or a union is made of; None for anything else."""
        if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
            return [ast.parse(annotation.value, mode="eval").body]
        if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
            return [annotation.left, annotation.right]
        if isinstance(annotation, ast.Subscript) and ast.unparse(annotation.value) in self.unions:
            members = annotation.slice
            return list(members.elts) if isinstance(members, ast.Tuple) else [members]
        return None

    def _event_name(self, annotation: ast.expr) -> Optional[str]:
        """The kili_events name a name or an attribute refers to, if it is one."""
        if isinstance(annotation, ast.Name):
            return self.events.get(annotation.id) or (annotation.id if self.star_events else None)
        if (
            isinstance(annotation, ast.Attribute)
            and isinstance(annotation.value, ast.Name)
            and annotation.value.id in self.event_modules
        ):
            return annotation.attr
        return None


def _event_patterns(name: str) -> list[str]:
    """The patterns sent for a kili_events name: a model's subject, a family's folder pattern.

    A family is sent as the pattern of its folder, so the plugin also receives the events Kili
    adds to the folder later.
    """
    # Imported here, not at the top: kili_events loads a pydantic model per event, which only
    # a plugin upload needs — not every `import kili`.
    import kili_events  # pylint: disable=import-outside-toplevel

    def is_sent_to_plugins(subject: str) -> bool:
        """System events, and events no project is attached to, never reach a plugin."""
        model = kili_events.EVENT_MODELS.get(subject)
        return not kili_events.is_system_event(subject) and (
            model is None or "project_id" in model.model_fields
        )

    def receives_any(pattern: str) -> bool:
        return any(is_sent_to_plugins(subject) for subject in kili_events.events_matching(pattern))

    if name == "AnyEvent":
        # every top-level family ('asset.*', 'label.*'…): a pattern starts with a name
        top_level = sorted(p for p in kili_events.FAMILY_PATTERNS.values() if p.count(".") == 1)
        return [pattern for pattern in top_level if receives_any(pattern)]
    if name in kili_events.FAMILY_PATTERNS:
        patterns = [kili_events.FAMILY_PATTERNS[name]]
    else:
        event = getattr(kili_events, name, None)
        if not (isinstance(event, type) and issubclass(event, kili_events.KiliEvent)) or (
            event is kili_events.KiliEvent
        ):
            raise ValueError(
                f"'{name}' is not a kili_events model or family of events: annotate the event"
                " with models (AssetSkippedEvent) or families (AssetWorkflowEvent)."
            )
        patterns = [event.subject()]
    if not receives_any(patterns[0]):
        raise ValueError(
            f"Kili never sends {name} to plugins: system events, and events of no project, do"
            " not reach them."
        )
    return patterns
