# jobtrail prototype entry point (the job tracker).
import argparse
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(prog="jobtrail")
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args(argv)
    if args.version:
        print("jobtrail 0.1.0-proto")
    else:
        print("jobtrail: prototype ready")
    return 0


if __name__ == "__main__":
    sys.exit(main())
