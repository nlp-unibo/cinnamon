import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

project = "Cinnamon"
copyright = "2025, Federico Ruggeri"
author = "Federico Ruggeri"
# The import resolves only with the ``sys.path`` entry above.
import cinnamon  # noqa: E402

release = cinnamon.__version__
version = release

extensions = [
    "sphinx.ext.napoleon",
    "sphinx.ext.autodoc",
    "sphinx.ext.githubpages",
    "sphinx.ext.viewcode",
    "sphinx.ext.intersphinx",
    "sphinx_autodoc_typehints",
]

intersphinx_mapping = {
    "python": ("https://docs.python.org/3", None),
    "pydantic": ("https://docs.pydantic.dev/latest", None),
}

# Autodoc imports each module, and ``InquirerPy`` ships with the ``cli`` extra only.
try:
    import InquirerPy  # noqa: F401
except ImportError:  # pragma: no cover - depends on the install extras
    autodoc_mock_imports = ["InquirerPy"]

napoleon_google_docstring = True
napoleon_numpy_docstring = True
napoleon_include_init_with_doc = False
napoleon_include_private_with_doc = False
napoleon_include_special_with_doc = True
napoleon_use_admonition_for_examples = False
napoleon_use_admonition_for_notes = False
napoleon_use_admonition_for_references = False
napoleon_use_ivar = False
napoleon_use_param = True
napoleon_use_rtype = True
napoleon_preprocess_types = False
napoleon_type_aliases = None
napoleon_attr_annotations = True

html_title = "Cinnamon"
html_theme = "pydata_sphinx_theme"
html_static_path = ["_static"]
html_css_files = ["custom.css"]
html_favicon = "_static/favicon.svg"

html_theme_options = {
    "logo": {
        "image_light": "_static/logo.svg",
        "image_dark": "_static/logo-dark.svg",
        "alt_text": "cinnamon",
    },
    "github_url": "https://github.com/nlp-unibo/cinnamon",
    "show_prev_next": True,
    "navbar_align": "left",
    "show_toc_level": 2,
    "secondary_sidebar_items": ["page-toc"],
    "icon_links": [
        {
            "name": "PyPI",
            "url": "https://pypi.org/project/cinnamon-core/",
            "icon": "fa-brands fa-python",
        },
    ],
}

html_context = {"default_mode": "auto"}

# Without this, the sidebar of these pages is a heading over an empty list.
html_sidebars = {
    "index": [],
    "quickstart": [],
    "comparison": [],
    "project/contributing": [],
}

# ``_redirects`` holds a stub for each page that moved, since GitHub Pages cannot
# issue a 301. ``_extra`` holds the introduction page.
html_extra_path = ["_redirects", "_extra"]
