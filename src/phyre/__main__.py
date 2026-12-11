"""Allow running PhyRE via `python3 -m phyre`."""

from .cli import main

if __name__ == "__main__":
    raise SystemExit(main())
