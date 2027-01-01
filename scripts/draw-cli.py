"""The former rules-based CLI is retired. Use the native draw.voice app."""
import argparse
from pathlib import Path
import sys


def main(argv=None):
    parser=argparse.ArgumentParser(description=__doc__,allow_abbrev=False)
    parser.add_argument('--output',type=Path,required=True)
    parser.parse_args(argv)
    print('Draft: no app-owned Gemma session attached. Open draw.voice to draw or export; no input read or file written.',file=sys.stderr)
    return 2
if __name__=='__main__':raise SystemExit(main())
