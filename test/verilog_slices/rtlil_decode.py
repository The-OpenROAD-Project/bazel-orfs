"""Prints an RTLIL text with yosys 0.71's handles decoded to names.

rtlil_decode.py <in.rtlil>
"""

import sys

from rtlil_names import decode

with open(sys.argv[1]) as f:
    sys.stdout.writelines(decode(f))
