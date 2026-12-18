import sys
from pathlib import Path

# Let tests import the project modules (config, models, ...) directly.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
