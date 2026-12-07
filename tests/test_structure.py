from __future__ import annotations

import importlib
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent.parent

REQUIRED_DIRECTORIES = (
    "database",
    "models",
    "routes",
    "templates",
    "static/css",
    "static/js",
    "static/images",
    "tests",
    "instance",
)

PYTHON_PACKAGES = (
    "database",
    "models",
    "routes",
    "tests",
)


def test_required_directories_exist():
    for rel_path in REQUIRED_DIRECTORIES:
        target = PROJECT_ROOT / rel_path
        assert target.is_dir(), f"Missing required directory: {rel_path}"


def test_python_packages_have_init_and_are_importable():
    for package_name in PYTHON_PACKAGES:
        init_file = PROJECT_ROOT / package_name / "__init__.py"
        assert init_file.is_file(), f"Missing __init__.py in package: {package_name}"
        module = importlib.import_module(package_name)
        assert module is not None
