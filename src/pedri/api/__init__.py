"""Thin FastAPI web backend for pedri."""

from pedri.api.app import app, create_app, get_web_dist_dir

__all__ = ["app", "create_app", "get_web_dist_dir"]
