"""Allow ``python -m pdf_toolkit``."""
import sys

from .cli import main

sys.exit(main())
