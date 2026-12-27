#!/usr/bin/env python3
"""Entrypoint: copy PREDICTED.json to /output/PREDICTED.json."""
import shutil
from pathlib import Path

src = Path(__file__).resolve().parent / "PREDICTED.json"
dst = Path("/output/PREDICTED.json")
dst.parent.mkdir(parents=True, exist_ok=True)
shutil.copyfile(src, dst)
print(dst.read_text())
