#!/usr/bin/env python3
"""Thin CLI Adapter: Merge adjacent runs with identical formatting in DOCX.

Delegates execution to Layer 1 Deep Seam: ccba_ooxml.docx.merge_runs (ADR-0035, ADR-0057).
"""

from __future__ import annotations

import argparse
import sys

from ccba_ooxml.docx import merge_runs

__all__ = ["merge_runs"]


def main() -> int:
    parser = argparse.ArgumentParser(description="Merge adjacent runs with identical formatting")
    parser.add_argument("input_directory", help="Unpacked docx directory")
    args = parser.parse_args()

    count, msg = merge_runs(args.input_directory)
    print(msg)
    return 0 if "Error" not in msg else 1


if __name__ == "__main__":
    sys.exit(main())
