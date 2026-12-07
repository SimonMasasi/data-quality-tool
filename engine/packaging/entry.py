"""PyInstaller entry script (a plain module path keeps relative imports out of it)."""

from engine.main import run

if __name__ == "__main__":
    run()
