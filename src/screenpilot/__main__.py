# Author: Victor Ibhafidon
# Date: 2026-12-30
# Purpose: python -m screenpilot entry point.
# Connections: Delegates to cli.main.

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
