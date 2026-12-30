import logging
from pathlib import Path

from src.demos.runner import run_demo


def main() -> None:
    run_demo(Path("output"))


if __name__ == "__main__":
    logging.basicConfig(level=logging.ERROR)
    main()
