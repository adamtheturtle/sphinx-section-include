"""Test parallel Sphinx readers."""

from collections.abc import Callable
from pathlib import Path
from typing import Literal

import pytest
from sphinx.testing.util import SphinxTestApp
from sphinx.util.parallel import parallel_available

from .test_directive import check_repeated_inclusion


@pytest.mark.skipif(
    condition=not parallel_available,
    reason="Sphinx parallel readers require POSIX",
)
@pytest.mark.parametrize(
    argnames="heading_style", argvalues=["section", "rubric"]
)
def test_repeated_inclusion_namespaces_targets(
    *,
    make_app: Callable[..., SphinxTestApp],
    tmp_path: Path,
    heading_style: Literal["section", "rubric"],
) -> None:
    """Check distinct anchors with parallel readers."""
    check_repeated_inclusion(
        make_app=make_app,
        tmp_path=tmp_path,
        parallel=2,
        heading_style=heading_style,
    )
