# © 2026 Bui Cong Nguyen · solluxlabs.com
"""Checks index.json against songs/ and recipes/ before a deploy (CI runs it; standard library only). The checks:
tools/songlib/check.py.   python tools/check.py"""
import os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from songlib.check import main  # noqa: E402

main()
