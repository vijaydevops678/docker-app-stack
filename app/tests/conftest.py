import os
import sys

# Make "import app" work when pytest runs from the repository root or from app/
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
