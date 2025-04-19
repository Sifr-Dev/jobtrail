# jobtrail prototype entry point (the job tracker).
import argparse
import sys


def main(argv=None):
    parser = argparse.ArgumentParser(prog="jobtrail")
    parser.add_argument("--version", action="store_true")
    args = parser.parse_args(argv)