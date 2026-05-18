#!/usr/bin/env python3
"""Thin wrapper kept for the suggested folder layout — delegates to ingest_data."""

import importlib.util
from pathlib import Path


def main() -> None:
    path = Path(__file__).resolve().parent / "ingest_data.py"
    spec = importlib.util.spec_from_file_location("_ingest_data", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("Unable to load ingest_data.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.main()


if __name__ == "__main__":
    main()
