[![Build Status](https://github.com/adamtheturtle/sphinx-section-include/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/adamtheturtle/sphinx-section-include/actions) [![PyPI](https://badge.fury.io/py/sphinx-section-include.svg)](https://badge.fury.io/py/sphinx-section-include)

# sphinx-section-include

Include selected reStructuredText sections in Sphinx documentation.

```console
$ pip install sphinx-section-include
```

Add to `conf.py`:

```python
"""Sphinx configuration."""

extensions = ["sphinx_section_include"]
```

Include a section from a file relative to the current document:

```rst
.. include-section:: manual.rst
   :section: Configuration
   :include-heading:
```

Omit `:include-heading:` to include only the section's contents.
Use `:section-path:` for nested headings or `:section-label:` for an RST label.
Use `:heading-style: rubric` for informal headings outside the document hierarchy.

See the [reference](https://github.com/adamtheturtle/sphinx-section-include/blob/main/API.rst) for selection, exclusions, and the Python API, or browse the [examples](https://github.com/adamtheturtle/sphinx-section-include/tree/main/sample/source).
To contribute, see the [contributor guide](https://github.com/adamtheturtle/sphinx-section-include/blob/main/CONTRIBUTING.rst).
