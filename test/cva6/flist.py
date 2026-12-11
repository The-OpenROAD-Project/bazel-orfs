"""CVA6's synthesis file list, as upstream's own synthesis recipe makes it.

Upstream builds the list it synthesizes in pd/synth/Makefile, target
pre_cva6_synth, out of core/Flist.cva6 and cv-hpdcache's
rtl/hpdcache.Flist:

- the lines of Flist.cva6 that name a ${VARIABLE}, except the
  instruction tracer, the +incdir+ lines and the line that pulls in
  hpdcache.Flist;
- then the lines of hpdcache.Flist that name one, except its +incdir+;
- reordered: every *_pkg.sv but hpdcache_pkg.sv first, then
  hpdcache_pkg.sv, then the rest, minus HPDCACHE_TARGET_CFG lines;
- read with -define HPDCACHE_ASSERT_OFF.

The recipe then swaps cv-hpdcache's behavioural RAMs (macros/behav) for
its black boxes (macros/blackbox), where a technology's RAMs go. This
flow keeps the behavioural models: AUTO_MEMORIES makes a macro of each,
from the model itself.

`labels` maps each path onto the archive that holds it: the submodules
are archives of their own (MODULE.bazel). Run it to print the list
flist.bzl carries; flist_test checks the two agree.
"""

import argparse
import re
import sys

VARIABLE = re.compile(r"\{\w*\}")

# Where each Flist variable and submodule path lives in Bazel, longest
# prefix first.
ARCHIVES = [
    ("${CVA6_REPO_DIR}/core/cvfpu/src/fpu_div_sqrt_mvp/", "@fpu_div_sqrt_mvp//:"),
    ("${CVA6_REPO_DIR}/core/cvfpu/", "@cvfpu//:"),
    ("${CVA6_REPO_DIR}/core/cache_subsystem/hpdcache/", "@cv_hpdcache//:"),
    ("${HPDCACHE_DIR}/", "@cv_hpdcache//:"),
    ("${CVA6_REPO_DIR}/", "@cva6//:"),
]


def _named(text, excluded):
    """Lines naming a variable, as `grep "{\\w*}" | grep -v ...` keeps them."""
    lines = []
    for line in text.splitlines():
        if not VARIABLE.search(line):
            continue
        if any(word in line for word in excluded):
            continue
        lines.append(line.strip())
    return lines


def synth_flist(cva6_flist, hpdcache_flist, target_cfg):
    """The ordered paths pd/synth/Makefile's pre_cva6_synth writes."""
    lines = _named(cva6_flist, ["instr_tracer", "incdir", "hpdcache.Flist"])
    lines += _named(hpdcache_flist, ["incdir"])
    hpdcache_pkg = [x for x in lines if "hpdcache_pkg.sv" in x]
    packages = [x for x in lines if "_pkg.sv" in x and "hpdcache_pkg.sv" not in x]
    rtl = [
        x
        for x in lines
        if "hpdcache_pkg.sv" not in x
        and "HPDCACHE_TARGET_CFG" not in x
        and "_pkg.sv" not in x
    ]
    ordered = packages + hpdcache_pkg + rtl
    return [x.replace("${TARGET_CFG}", target_cfg) for x in ordered]


def label(path):
    for prefix, repo in ARCHIVES:
        if path.startswith(prefix):
            return repo + path[len(prefix) :]
    sys.exit("flist: no archive holds " + path)


def labels(cva6_flist, hpdcache_flist, target_cfg):
    paths = synth_flist(cva6_flist, hpdcache_flist, target_cfg)
    if len(set(paths)) != len(paths):
        sys.exit("flist: a file is listed twice")
    return [label(p) for p in paths]


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--target-cfg", required=True)
    parser.add_argument("cva6_flist")
    parser.add_argument("hpdcache_flist")
    args = parser.parse_args()
    with open(args.cva6_flist) as f:
        cva6 = f.read()
    with open(args.hpdcache_flist) as f:
        hpdcache = f.read()
    for item in labels(cva6, hpdcache, args.target_cfg):
        print(item)


if __name__ == "__main__":
    main()
