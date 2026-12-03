#!/usr/bin/python3
import sys
sys.path.insert(0, "/usr/share/tvwatch")
from tvwatch.app import main
sys.exit(main() or 0)
