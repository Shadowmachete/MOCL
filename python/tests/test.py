import mocl
from pathlib import Path
from pprint import pprint

# Shared fixtures live in <repo root>/examples/
EXAMPLES = Path(__file__).resolve().parents[2] / "examples"

pprint(mocl.load(str(EXAMPLES / "config.mocl")))

pprint(mocl.load(str(EXAMPLES / "test_config.mocl")))
