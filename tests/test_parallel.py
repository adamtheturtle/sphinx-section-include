"""Test parallel Sphinx readers."""

import pytest
from sphinx.util.parallel import parallel_available

from .test_directive import RepeatedInclusionCases


@pytest.mark.skipif(
    condition=not parallel_available,
    reason="Sphinx parallel readers require POSIX",
)
class TestParallelReader(RepeatedInclusionCases):
    """Read documents in parallel."""

    parallel = 2
