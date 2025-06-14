import sys
sys.path.insert(0, ".")

from jobtrail.cli import main


def test_main_returns_zero():
    assert main([]) == 0
    assert main(["--version"]) == 0
