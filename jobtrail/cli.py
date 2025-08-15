# jobtrail prototype entry point (the job tracker).
import argparse
import sys


def greet(name):
    return f"hello, {name}"


def main(argv=None):
    parser = argparse.ArgumentParser(prog="jobtrail")
    parser.add_argument("--version", action="store_true")
    parser.add_argument("name", nargs="?")