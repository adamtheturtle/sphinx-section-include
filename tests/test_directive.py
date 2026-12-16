"""Section inclusion works across source directories and output
builders.
"""

import base64
import textwrap
from collections.abc import Callable
from pathlib import Path
from typing import ClassVar, Literal, override

import pytest
from bs4 import BeautifulSoup
from docutils import nodes
from sphinx.application import Sphinx
from sphinx.builders.html import StandaloneHTMLBuilder
from sphinx.errors import NoUri
from sphinx.testing.util import SphinxTestApp
from sphinx.util.docutils import SphinxDirective

from sphinx_section_include._types import is_string_list
from sphinx_section_include.directive import resolve_included_references


class OwnershipProbe(SphinxDirective):
    """Inspect copied content before document transforms run."""

    @override
    def run(self) -> list[nodes.Node]:
        """Require every copied node to belong to the consuming
        document.
        """
        document = self.state.document
        assert "Included instructions." in document.astext()
        assert all(node.document is document for node in document.findall())
        return []


def write_project(*, root: Path, directive: str) -> None:
    """Create an independent Sphinx consumer with nested source files."""
    files = {
        ("conf.py"): (
            "extensions = ['sphinx_section_include']\nproject = 'Example'\n"
        ),
        ("index.rst"): (
            "Index\n=====\n\n.. toctree::\n\n   manual/source\n   manual/o"
            "ther\n   overview\n"
        ),
        "manual/source.rst": textwrap.dedent(
            text="""\
            Source manual
            =============

            Parent
            ------

            .. _configuration:

            Configuration
            ~~~~~~~~~~~~~

            .. include:: details.txt

            See Details_ and Outside_.
            See :ref:`configuration` and :doc:`other`.
            Visit `external <https://example.com/>`_.
            Download `asset <asset.txt>`_.

            .. image:: pixel.png

            Details
            ^^^^^^^

            Local details.

            Outside
            ~~~~~~~

            Other source content.
            """
        ),
        ("manual/details.txt"): (
            "Included instructions.\n\n.. code-block:: text\n\n   whites"
            "pace   matters\n"
        ),
        ("manual/other.rst"): (
            "Other manual\n============\n\nMore information.\n"
        ),
        "manual/asset.txt": "Download content.\n",
        "overview.rst": "Overview\n========\n\n" + directive,
    }
    root.mkdir(parents=True)
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(data=content)
    _ = (root / "manual/pixel.png").write_bytes(
        data=base64.b64decode(
            s="iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR"
            "42mP8/x8AAwMCAO+a2ioAAAAASUVORK5CYII="
        )
    )


@pytest.mark.parametrize(
    argnames="buildername", argvalues=["html", "dirhtml", "text", "latex"]
)
@pytest.mark.parametrize(argnames="include_heading", argvalues=[False, True])
@pytest.mark.parametrize(
    argnames="heading_style", argvalues=["section", "rubric"]
)
def test_include_preserves_content_and_links(
    *,
    make_app: Callable[..., SphinxTestApp],
    tmp_path: Path,
    buildername: str,
    include_heading: bool,
    heading_style: Literal["section", "rubric"],
) -> None:
    """Included content, references, and resources retain their origin."""
    directive = (
        ".. include-section:: manual/source.rst\n"
        "   :section-path:\n      Parent\n      Configuration\n"
        f"   :heading-style: {heading_style}\n"
    )
    if include_heading:
        directive += "   :include-heading:\n"
    directive += "\n.. ownership-probe::\n"
    source = tmp_path / "source"
    write_project(root=source, directive=directive)
    app = make_app(
        srcdir=source, buildername=buildername, exception_on_warning=True
    )
    app.add_directive(name="ownership-probe", cls=OwnershipProbe)
    app.build()
    assert app.statuscode == 0
    assert app.warning.getvalue() == ""
    tree = app.env.get_doctree(docname="overview")
    assert "Included instructions." in tree.astext()
    assert "Other source content." not in tree.astext()
    if heading_style == "rubric":
        assert len(list(tree.findall(condition=nodes.section))) == 1
        rubrics = list(tree.findall(condition=nodes.rubric))
        assert [node.astext() for node in rubrics] == (
            ["Configuration", "Details"] if include_heading else ["Details"]
        )
        assert "Details" not in app.env.tocs["overview"].astext()
        for rubric in rubrics:
            assert rubric.source is not None
            assert rubric.source.endswith("manual/source.rst")
            assert rubric.line is not None
            ids: object = rubric["ids"]
            assert is_string_list(ids)
            for identity in ids:
                assert tree.ids[identity] is rubric
    else:
        assert len(list(tree.findall(condition=nodes.section))) == (
            3 if include_heading else 2
        )
    if buildername in {"html", "dirhtml"}:
        filename = (
            "overview.html" if buildername == "html" else "overview/index.html"
        )
        soup = BeautifulSoup(
            markup=(Path(app.outdir) / filename).read_text(),
            features="html.parser",
        )
        content = soup.select_one(selector="div.body")
        assert content is not None
        links = {
            a.get_text(): str(object=a.get(key="href"))
            for a in content.select(selector="a[href]")
        }
        assert links["Details"].startswith("#section-include-")
        assert soup.find(id=links["Details"][1:]) is not None
        if include_heading:
            assert links["Configuration"].startswith("#section-include-")
            assert soup.find(id=links["Configuration"][1:]) is not None
        assert links["Outside"] == (
            "manual/source.html#outside"
            if buildername == "html"
            else "../manual/source/#outside"
        )
        assert links["Other manual"] == (
            "manual/other.html"
            if buildername == "html"
            else "../manual/other/"
        )
        assert links["external"] == "https://example.com/"
        assert links["asset"] == (
            "manual/asset.txt"
            if buildername == "html"
            else "../manual/source/asset.txt"
        )
        image = content.select_one(selector="img")
        assert image is not None
        assert "pixel.png" in str(object=image["src"])
    dependencies = {
        Path(path).as_posix() for path in app.env.dependencies["overview"]
    }
    assert any(path.endswith("manual/source.rst") for path in dependencies)
    assert any(path.endswith("manual/details.txt") for path in dependencies)


class RepeatedInclusionCases:
    """Check distinct anchors with each reader configuration."""

    parallel: ClassVar[int]

    @pytest.mark.parametrize(
        argnames="heading_style", argvalues=["section", "rubric"]
    )
    def test_repeated_inclusion_namespaces_targets(
        self,
        *,
        make_app: Callable[..., SphinxTestApp],
        tmp_path: Path,
        heading_style: Literal["section", "rubric"],
    ) -> None:
        """Serial and parallel readers retain separate excerpt anchors."""
        directive = (
            ".. include-section:: manual/source.rst\n   :section-label: co"
            "nfiguration\n   :include-heading:\n"
            f"   :heading-style: {heading_style}\n\n"
        )
        source = tmp_path / "source"
        inclusion_count = 2
        write_project(root=source, directive=directive * inclusion_count)
        _ = (source / "second.rst").write_text(
            data="Second page\n===========\n\n" + directive
        )
        index = source / "index.rst"
        _ = index.write_text(data=index.read_text() + "   second\n")
        app = make_app(
            srcdir=source, parallel=self.parallel, exception_on_warning=True
        )
        app.build()
        assert app.warning.getvalue() == ""
        soup = BeautifulSoup(
            markup=(Path(app.outdir) / "overview.html").read_text(),
            features="html.parser",
        )
        ids = [node["id"] for node in soup.select(selector="[id]")]
        assert len(ids) == len(set(ids))
        assert (
            len(soup.select(selector="[id$='-configuration']"))
            == inclusion_count
        )
        second = BeautifulSoup(
            markup=(Path(app.outdir) / "second.html").read_text(),
            features="html.parser",
        )
        first_ids = {
            str(object=node["id"])
            for node in soup.select(selector="[id^='section-include-']")
        }
        second_ids = {
            str(object=node["id"])
            for node in second.select(selector="[id^='section-include-']")
        }
        assert bool(first_ids)
        assert bool(second_ids)
        assert first_ids.isdisjoint(second_ids)


class TestSerialReader(RepeatedInclusionCases):
    """Read one document at a time."""

    parallel = 1


def test_exclusions_and_incremental_dependencies(
    *, make_app: Callable[..., SphinxTestApp], tmp_path: Path
) -> None:
    """Changing only an included file refreshes an excerpt and its
    exclusions.
    """
    source = tmp_path / "source"
    write_project(
        root=source,
        directive=(
            ".. include-section:: manual/source.rst\n   :section-label: co"
            "nfiguration\n   :exclude-sections: Details\n"
        ),
    )
    app = make_app(srcdir=source, exception_on_warning=True)
    app.build()
    output = Path(app.outdir) / "overview.html"
    assert "Included instructions." in output.read_text()
    assert "Local details." not in output.read_text()
    _ = (source / "manual/details.txt").write_text(
        data="Updated instructions.\n"
    )
    app.build()
    assert "Updated instructions." in output.read_text()
    assert app.warning.getvalue() == ""


@pytest.mark.parametrize(
    argnames=("source_name", "options", "message"),
    argvalues=[
        ("../outside.rst", ":section: Parent", "within the source directory"),
        (
            "manual/source.txt",
            ":section: Parent",
            "within the source directory",
        ),
        ("overview.rst", ":section: Overview", "cannot include itself"),
        ("missing.rst", ":section: Parent", "does not exist"),
        ("manual/source.rst", "", "requires exactly one"),
        (
            "manual/source.rst",
            ":section: Parent\n:heading-style: paragraph",
            "invalid option value",
        ),
        (
            "manual/source.rst",
            ":section: Parent\n:heading-style:",
            "invalid option value",
        ),
        (
            "manual/source.rst",
            ":section: Parent\n:section-label: configuration",
            "requires exactly one",
        ),
        (
            "manual/source.rst",
            ":section: Parent\n:section-path: Parent",
            "requires exactly one",
        ),
        (
            "manual/source.rst",
            ":section-label: configuration\n:section-path: Parent",
            "requires exactly one",
        ),
        ("manual/source.rst", ":section-path:", "invalid option value"),
        (
            "manual/source.rst",
            ":section: Parent / Configuration",
            "Expected one section",
        ),
        (
            "manual/source.rst",
            ":section: #configuration",
            "Expected one section",
        ),
        (
            "manual/source.rst",
            ":section-label: #configuration",
            "Expected one section",
        ),
        ("manual/source.rst", ":section: Missing", "Expected one section"),
        (
            "manual/source.rst",
            ":section-label: configuration\n:exclude-sections: Missing",
            "Expected one section",
        ),
        (
            "manual/source.rst",
            (
                ":section-label: configuration\n"
                ":exclude-section-labels: configuration"
            ),
            "must be descendants",
        ),
    ],
)
def test_invalid_inputs_report_errors(
    *,
    make_app: Callable[..., SphinxTestApp],
    tmp_path: Path,
    source_name: str,
    options: str,
    message: str,
) -> None:
    """Invalid selections produce explicit build errors."""
    directive = f".. include-section:: {source_name}\n" + "".join(
        "   " + line + "\n" for line in options.splitlines()
    )
    source = tmp_path / "source"
    write_project(root=source, directive=directive)
    app = make_app(srcdir=source)
    app.build()
    assert message in app.warning.getvalue()


def test_circular_inclusion_reports_error(
    *, make_app: Callable[..., SphinxTestApp], tmp_path: Path
) -> None:
    """Cycles are rejected without unbounded parser recursion."""
    source = tmp_path / "source"
    write_project(
        root=source,
        directive=(
            ".. include-section:: manual/source.rst\n   :section: Parent\n"
        ),
    )
    _ = (source / "manual/source.rst").write_text(
        data="Source\n======\n\nParent\n------\n\n.. include-section:: othe"
        "r.rst\n   :section: Other\n"
    )
    _ = (source / "manual/other.rst").write_text(
        data="Other\n=====\n\n.. include-section:: source.rst\n   :sectio"
        "n: Parent\n"
    )
    app = make_app(srcdir=source)
    app.build()
    assert "Circular section include" in app.warning.getvalue()


def test_external_resources_and_cross_references(
    *, make_app: Callable[..., SphinxTestApp], tmp_path: Path
) -> None:
    """Remote resources and references outside an excerpt retain their
    targets.
    """
    source = tmp_path / "source"
    write_project(
        root=source,
        directive=(
            ".. include-section:: manual/source.rst\n"
            "   :section-label: configuration\n"
        ),
    )
    path = source / "manual/source.rst"
    _ = path.write_text(
        data=path.read_text()
        .replace(
            "See Details_ and Outside_.",
            "See Details_ and Outside_.\n\n"
            "See :ref:`outside-label`, :py:func:`unknown_function`, "
            "and :term:`External term`.\n\n"
            ".. image:: https://example.com/remote.png\n\n"
            "Link `query <?view=all>`_.",
        )
        .replace("Outside\n~~~~~~~", ".. _outside-label:\n\nOutside\n~~~~~~~")
    )
    other = source / "manual/other.rst"
    _ = other.write_text(
        data=other.read_text()
        + "\n.. glossary::\n\n   External term\n      Term definition.\n"
    )
    app = make_app(srcdir=source, exception_on_warning=True)
    app.build()
    html = (Path(app.outdir) / "overview.html").read_text()
    assert 'src="https://example.com/remote.png"' in html
    assert 'href="manual/source.html#outside-label"' in html
    assert 'href="manual/source.html?view=all"' in html
    assert "unknown_function" in html
    assert 'href="manual/other.html#term-External-term"' in html
    assert app.warning.getvalue() == ""


class LinklessHTMLBuilder(StandaloneHTMLBuilder):
    """Provide an HTML reader without usable document links when requested."""

    name = "linkless-html"
    links_available: bool = True

    @override
    def get_relative_uri(
        self,
        from_: str,
        to: str,
        typ: str | None = None,  # noqa: NOD001 - Sphinx builder signature
    ) -> str:
        """Resolve links only while the builder provides document URIs."""
        if not self.links_available:
            raise NoUri(from_, to)
        return super().get_relative_uri(from_=from_, to=to, typ=typ)


def setup(app: Sphinx, /) -> None:
    """Register the test builder through Sphinx's extension interface."""
    app.add_builder(builder=LinklessHTMLBuilder)


def test_builder_without_document_uris(
    *,
    make_app: Callable[..., SphinxTestApp],
    tmp_path: Path,
) -> None:
    """A builder without document links keeps the readable reference
    content.
    """
    source = tmp_path / "source"
    write_project(
        root=source,
        directive=(
            ".. include-section:: manual/source.rst\n"
            "   :section-label: configuration\n"
        ),
    )
    app = make_app(
        srcdir=source,
        buildername="linkless-html",
        confoverrides={
            "extensions": ["sphinx_section_include", "tests.test_directive"]
        },
        exception_on_warning=True,
    )
    app.build()
    assert isinstance(app.builder, LinklessHTMLBuilder)
    app.builder.links_available = False
    tree = app.env.get_doctree(docname="overview")
    resolve_included_references(app, tree, "overview")
    assert "Outside" in tree.astext()
    assert not any(
        node.get(key="section_include_origin")
        for node in tree.findall(condition=nodes.reference)
    )


def test_nested_excerpts_keep_their_reference_origins(
    *, make_app: Callable[..., SphinxTestApp], tmp_path: Path
) -> None:
    """Wrapping an excerpt again preserves links to its original
    document.
    """
    source = tmp_path / "source"
    write_project(
        root=source,
        directive=(
            ".. include-section:: manual/source.rst\n"
            "   :section-path:\n      Parent\n      Configuration\n"
        ),
    )
    _ = (source / "manual/other.rst").write_text(
        data="Other manual\n============\n\n"
        "Excerpt\n-------\n\nSee Neighbor_.\n\n"
        "Link `folder <assets/>`_.\n\n"
        "Neighbor\n--------\n\nNeighboring content.\n"
    )
    path = source / "manual/source.rst"
    _ = path.write_text(
        data=path.read_text().replace(
            "See Details_ and Outside_.",
            "See Details_ and Outside_.\n\n"
            ".. include-section:: other.rst\n   :section: Excerpt\n",
        )
    )
    app = make_app(srcdir=source, exception_on_warning=True)
    app.build()
    html = (Path(app.outdir) / "overview.html").read_text()
    assert 'href="manual/other.html#neighbor"' in html
    assert 'href="manual/assets/"' in html
    assert "Neighboring content." not in html
    assert app.warning.getvalue() == ""


COLLIDING_SECTIONS = """\
Selectors
=========

Root / API
----------

A
~

.. _chosen:

B
^

Nested marker.

A / B
~~~~~

Literal marker.

Child / leaf
^^^^^^^^^^^^

Child marker.

#chosen
~~~~~~~

Hash marker.
"""


@pytest.mark.parametrize(
    argnames=("options", "present", "absent"),
    argvalues=[
        (":section: A / B", "Literal marker.", "Nested marker."),
        (":section: #chosen", "Hash marker.", "Nested marker."),
        (":section-label: chosen", "Nested marker.", "Hash marker."),
        (
            ":section-path:\n   Root / API\n   A\n   B",
            "Nested marker.",
            "Literal marker.",
        ),
        (
            ":section-path:\n   Root / API\n   A / B\n   Child / leaf",
            "Child marker.",
            "Literal marker.",
        ),
        (
            ":section: Root / API\n:exclude-sections:\n   A / B\n   #chosen",
            "Nested marker.",
            "Literal marker.",
        ),
        (
            ":section: Root / API\n:exclude-section-labels: chosen",
            "Hash marker.",
            "Nested marker.",
        ),
        (
            (
                ":section: Root / API\n:exclude-section-paths:\n"
                '   ["A", "B"]\n   ["A / B", "Child / leaf"]'
            ),
            "Literal marker.",
            "Nested marker.",
        ),
        (
            (
                ":section: Root / API\n:exclude-sections: #chosen\n"
                ":exclude-section-labels: chosen\n"
                ':exclude-section-paths: ["A / B", "Child / leaf"]'
            ),
            "Literal marker.",
            "Child marker.",
        ),
    ],
)
def test_colliding_titles_paths_and_labels(
    *,
    make_app: Callable[..., SphinxTestApp],
    tmp_path: Path,
    options: str,
    present: str,
    absent: str,
) -> None:
    """Explicit inclusion and exclusion modes retain their own meaning."""
    source = tmp_path / "source"
    directive = ".. include-section:: manual/source.rst\n" + "".join(
        "   " + line + "\n" for line in options.splitlines()
    )
    write_project(root=source, directive=directive)
    _ = (source / "manual/source.rst").write_text(data=COLLIDING_SECTIONS)
    app = make_app(srcdir=source, exception_on_warning=True)
    app.build()
    text = app.env.get_doctree(docname="overview").astext()
    assert present in text
    assert absent not in text
    if "exclude-section-paths" in options:
        assert "Child marker." not in text
    if "exclude-sections" in options:
        assert "Hash marker." not in text
    assert app.warning.getvalue() == ""


@pytest.mark.parametrize(
    argnames="value",
    argvalues=[
        "",
        "not-json",
        '"Parent"',
        "{}",
        "[]",
        '["Parent", 1]',
        '["Parent", " "]',
    ],
)
def test_invalid_excluded_paths_report_errors(
    *,
    make_app: Callable[..., SphinxTestApp],
    tmp_path: Path,
    value: str,
) -> None:
    """Malformed paths fail rather than becoming literal title
    selectors.
    """
    source = tmp_path / "source"
    write_project(
        root=source,
        directive=(
            ".. include-section:: manual/source.rst\n"
            "   :section: Parent\n"
            f"   :exclude-section-paths: {value}\n"
        ),
    )
    app = make_app(srcdir=source)
    app.build()
    assert "invalid option value" in app.warning.getvalue()
