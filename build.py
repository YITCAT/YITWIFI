"""兼容入口：转发到 scripts/build.py。"""

from scripts.build import main

if __name__ == "__main__":
    raise SystemExit(main())
