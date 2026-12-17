"""uee_bench: underwater enhancement on an embedded CPU, timed and scored."""


def main() -> None:
    import sys

    from .cli import main as cli_main

    sys.exit(cli_main())
