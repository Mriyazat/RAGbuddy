"""DocTree: build a hierarchical tree-of-contents index from a PDF.

Public entry points:
    build_doctree(pdf_path, ...)        # high-level convenience wrapper
    build_doctree_main(pdf_path, opt)   # main async-driven builder
"""
from .doc_tree import build_doctree, build_doctree_main
from .utils import ConfigLoader

__all__ = ["build_doctree", "build_doctree_main", "ConfigLoader"]
