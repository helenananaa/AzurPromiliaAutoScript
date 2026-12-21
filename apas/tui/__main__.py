import argparse

from autoscript.client import Client
from autoscript.files import ConsoleError, check

from .app import ConsoleTUI


def main():
    parser = argparse.ArgumentParser(description="APAS 终端控制台")
    parser.add_argument("--connect", type=int, default=25560, metavar="PORT")
    parser.add_argument("-i", "--instance", type=int, default=1)
    args = parser.parse_args()
    try:
        client = Client(args.connect).connect()
        check(1 <= args.instance <= len(client.labels), "实例序号超出范围")
    except ConsoleError as exc:
        parser.error(str(exc))
    ConsoleTUI(client, args.instance - 1).run()


if __name__ == "__main__":
    main()
