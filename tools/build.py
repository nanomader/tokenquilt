"""Build the command from source with the Python standard library."""

import argparse
import shutil
import tempfile
import zipapp
from pathlib import Path


def build(dest, interpreter="/usr/bin/env python3"):
    root = Path(__file__).resolve().parents[1]
    with tempfile.TemporaryDirectory() as work:
        staging = Path(work)
        package = staging / "tokenquilt"
        package.mkdir()
        for module in (root / "tokenquilt").glob("*.py"):
            shutil.copyfile(module, package / module.name)
        shutil.copytree(root / "tokenquilt/icons", package / "icons")
        shutil.copyfile(root / "LICENSE", staging / "LICENSE")
        zipapp.create_archive(
            staging, dest, interpreter=interpreter, main="tokenquilt.cli:main", compressed=True
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--interpreter", default="/usr/bin/env python3")
    args = parser.parse_args()
    build(args.output, args.interpreter)
