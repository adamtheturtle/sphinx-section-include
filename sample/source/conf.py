"""An independent consumer of parsed section inclusion."""

# Sphinx requires lowercase names for its configuration settings.
# pylint: disable=invalid-name

extensions = ["sphinx_section_include"]
project = "Section inclusion example"

extensions = [*extensions, "sphinx.ext.coverage"]

coverage_modules = ["sphinx_section_include"]
