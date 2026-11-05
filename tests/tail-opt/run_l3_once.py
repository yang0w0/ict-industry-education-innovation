#!/usr/bin/env python3
"""One L3 minute through the corrected frozen campaign and audit."""
import sys
from verify_fixes import main

if __name__ == "__main__":
    if "--arms" not in sys.argv:
        sys.argv.extend(["--arms", "l3_on"])
    main()
