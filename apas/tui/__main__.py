import argparse

from autoscript.client import Client
from autoscript.files import ConsoleError, check

from .app import ConsoleTUI


def main():
    parser = argparse.ArgumentParser(description="APAS 终端控制台")
    parser.add_argument("--connect", type=int, default=25560, metavar="PORT")
    args = parser.parse_args()
    try:
        client = Client(args.connect).connect()
        check(len(client.labels) == 1, "独立控制台仅支持单个 APAS 实例")
    except ConsoleError as exc:
        parser.error(str(exc))
    ConsoleTUI(client).run()


if __name__ == "__main__":
    main()
