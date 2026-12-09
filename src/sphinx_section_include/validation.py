"""Scope caller-owned validation to copied section excerpts."""

from collections.abc import Callable, Generator, Sequence
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass

from docutils import nodes
from sphinx.environment import BuildEnvironment
from sphinx.util.docutils import SphinxDirective
from sphinx.util.nodes import process_only_nodes
from sphinx.util.tags import Tags


@dataclass(frozen=True, kw_only=True)
class _Validation:
    """One callback active within a Sphinx environment."""

    environment: BuildEnvironment
    validate: Callable[[Sequence[nodes.Node]], None]
    resolve_only_with: Tags | None


_validations: ContextVar[tuple[_Validation, ...]] = ContextVar(
    "section_validations", default=()
)


@contextmanager
def validate_sections(
    *,
    directive: SphinxDirective,
    validate: Callable[[Sequence[nodes.Node]], None],
    resolve_only_with: Tags | None = None,
) -> Generator[None]:
    """Validate copied excerpts within this environment and scope.

    The callback receives each include-section result after exclusions and
    heading conversion, before target registration. It should inspect the
    nodes without mutating them and raise ValueError to reject an excerpt.
    Pass the active Sphinx tags to resolve ``only`` blocks on the copied
    content before validation and target registration.
    Nested scopes replace their environment's callback and restore it on
    success or failure. Other environments and includes outside the scope are
    unaffected.
    """
    token = _validations.set(
        (
            *_validations.get(),
            _Validation(
                environment=directive.env,
                validate=validate,
                resolve_only_with=resolve_only_with,
            ),
        )
    )
    try:
        yield
    finally:
        _validations.reset(token)


def validate_content(
    *, directive: SphinxDirective, content: list[nodes.Node]
) -> list[nodes.Node]:
    """Prepare and validate the excerpt in the innermost matching
    scope.
    """
    for validation in reversed(_validations.get()):
        if validation.environment is directive.env:
            if validation.resolve_only_with is not None:
                container = nodes.container("", *content)
                process_only_nodes(
                    document=container, tags=validation.resolve_only_with
                )
                content = container.children
            validation.validate(content)
            break
    return content
