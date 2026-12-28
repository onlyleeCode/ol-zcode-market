#!/usr/bin/env python3
"""Locate the plugin main script and forward all arguments unchanged."""
from __future__ import annotations

import runpy
import sys
from pathlib import Path


def main() -> int:
    target = Path(__file__).resolve().parents[3] / "scripts" / "oil_zcode_title.py"
    if not target.is_file():
        sys.stderr.write("未找到插件主脚本：%s\n" % target)
        return 1
    sys.path.insert(0, str(target.parent))
    sys.argv[0] = str(target)
    runpy.run_path(str(target), run_name="__main__")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
