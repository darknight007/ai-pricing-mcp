"""conftest.py — adds workspace root to sys.path so package imports work."""
import sys
import os

# Add workspace root so `services.mcp_server` is importable
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", "..")))
