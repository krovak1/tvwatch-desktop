#!/usr/bin/env python3
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tvwatch.app import main
sys.exit(main() or 0)
