#!/bin/sh
# usage: headroom_period_test.sh <openroad> <headroom.tcl> <tcl> <verilog>
#          <lef count> <lef>... <lib>...
set -e
openroad=$1
HEADROOM_TCL=$2
tcl=$3
VERILOG=$4
n=$5
shift 5
LEFS=""
while [ "$n" -gt 0 ]; do
  LEFS="$LEFS $1"
  shift
  n=$((n - 1))
done
LIBS="$*"
export HEADROOM_TCL VERILOG LEFS LIBS
exec "$openroad" -exit -no_init -no_splash "$tcl"
