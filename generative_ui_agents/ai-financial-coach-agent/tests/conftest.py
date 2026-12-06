import sys
from pathlib import Path

# Make the agent package (agent/app/...) importable as ``app``.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "agent"))
