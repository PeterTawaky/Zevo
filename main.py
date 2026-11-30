import sys


def _entry() -> int:
    if "--selftest" in sys.argv:
        from zevo.selftest import run

        i = sys.argv.index("--selftest")
        log = sys.argv[i + 1] if len(sys.argv) > i + 1 else None
        return run(log)
    from zevo.app import main

    return main()


if __name__ == "__main__":
    sys.exit(_entry())
