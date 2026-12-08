# Per-module re-canonicalization for parallel partition synthesis.
#
# Reads the global canonicalize/keep RTLIL, prunes to the single
# hierarchy rooted at the target module, blackboxes the kept-module
# children to preserve partition boundaries, and writes a self-contained
# per-module RTLIL slice. The resulting file is byte-stable under
# upstream Chisel/Verilog edits that don't touch the target module's
# body, restoring incremental synth cache hits for the partition action
# that consumes it.
#
# Environment:
#   SYNTH_CHECKPOINT       - global RTLIL (canonicalize.rtlil or keep.rtlil)
#   MODULE_TARGET_NAME     - bare name (from SYNTH_KEEP_MODULES) of the target module
#   MODULE_BLACKBOXES      - space-separated bare names to blackbox
#   MODULE_RTLIL_OUT       - output path for the per-module RTLIL slice
#   MODULE_NAME_OUT        - sidecar that receives the canonical name of the target
#
# We do NOT override DESIGN_NAME because ORFS's Makefile derives
# RESULTS_DIR/LOG_DIR/etc. from it; the surrounding macro's DESIGN_NAME
# stays in effect so paths resolve correctly. The actual yosys top after
# hierarchy -top is the resolved canonical form of MODULE_TARGET_NAME,
# written to MODULE_NAME_OUT for the partition action to pass as
# DESIGN_NAME to synth.tcl downstream.

# Deliberately do NOT source synth_preamble.tcl: that script sets up ABC,
# lib files and the yosys-slang plugin — none of which this pure
# read_rtlil → blackbox → write_rtlil step needs, and some of which
# expect inputs (.lib files) that aren't materialised
# until the surrounding macro's actual synth runs.
#
# `yosys -import` makes the yosys built-in commands callable without the
# `yosys::` namespace prefix; normally synth_preamble.tcl does it for us.
yosys -import

# Resolve a bare module name (e.g. "Foo") to its canonical form by
# scanning the checkpoint RTLIL for `module` lines. Same algorithm as
# synth_partition.sh, kept here so this script is self-contained.
#
# yosys spells a module three ways, and a design can contain all three:
#
#   \Foo                          unparameterized
#   $paramod\Foo\W=1              parameterized, named form
#   $paramod$<hash>\Foo           parameterized, hashed form
#
# plus the `Foo$Top.path.to.inst` form uniquified instances take. The
# design's own name is the component after the first backslash in every
# mangled form, so that is what is compared. Matching only `module \X`
# found nothing at all in a design that parameterizes its submodules.
#
# Since yosys 0.71 a module line names a handle into the metadata block's
# twines (`module $pub@12  # \Foo`, `root 12 "Foo"`, `suffix 13 12 "$x"`);
# a public handle stands for `\` and its text. rtlil_names.py's decode()
# reads the same table.
set rtlil_modules [list]
set twine_prefix [dict create]
set twine_own [dict create]
set in_metadata 0
set fp [open $::env(SYNTH_CHECKPOINT) r]
while {[gets $fp line] >= 0} {
    if {$line eq "metadata"} {
        set in_metadata 1
    } elseif {$in_metadata && $line eq "end"} {
        set in_metadata 0
    } elseif {$in_metadata && [regexp {^\s+root (\d+) "(.*)"$} $line _ n quoted]} {
        dict set twine_own $n [subst -nocommands -novariables $quoted]
    } elseif {$in_metadata && [regexp {^\s+suffix (\d+) (\d+) "(.*)"$} $line _ n prefix quoted]} {
        dict set twine_own $n [subst -nocommands -novariables $quoted]
        dict set twine_prefix $n $prefix
    } elseif {[regexp {^module (\S+)} $line _ name]} {
        lappend rtlil_modules $name
    }
}
close $fp
set rtlil_twines [expr {[dict size $twine_own] > 0}]

proc twine_text {n} {
    set text [dict get $::twine_own $n]
    while {[dict exists $::twine_prefix $n]} {
        set n [dict get $::twine_prefix $n]
        set text [dict get $::twine_own $n]$text
    }
    return $text
}

set decoded [list]
foreach name $rtlil_modules {
    if {[regexp {^\$(pub|priv)@(\d+)$} $name _ kind n]} {
        set name [twine_text $n]
        if {$kind eq "pub"} {
            set name "\\$name"
        }
    }
    lappend decoded $name
}
set rtlil_modules $decoded

# The design's name for an RTLIL module, stripped of yosys's mangling.
proc rtlil_base_name {name} {
    if {[string index $name 0] eq "\\"} {
        return [string range $name 1 end]
    }
    set parts [split $name "\\"]
    if {[llength $parts] >= 2} {
        return [lindex $parts 1]
    }
    return $name
}

proc resolve_canonical {bare modules} {
    foreach m $modules {
        if {$m eq $bare} { return $m }
    }
    foreach m $modules {
        if {[rtlil_base_name $m] eq $bare} { return $m }
    }
    # Uniquified instances: slang names a module
    # `Foo$Top.path.to.inst`. Matching on the demangled name rather than
    # the raw one, because the raw form carries the leading backslash
    # every RTLIL identifier has.
    foreach m $modules {
        if {[string match "${bare}\$*" [rtlil_base_name $m]]} { return $m }
    }
    error "synth_canonicalize_module: '$bare' not present in checkpoint"
}

set bare_design $::env(MODULE_TARGET_NAME)
set canonical_design [resolve_canonical $bare_design $rtlil_modules]

read_rtlil $::env(SYNTH_CHECKPOINT)

# Step 1: prune to the target's hierarchy.
#
# `hierarchy -check -top X` deletes every non-blackbox module not in X's
# call tree (same mechanism ORFS uses in synth_canonicalize.tcl to scope
# the design to DESIGN_NAME). Library blackboxes (stdcells, SRAMs,
# SHARED_LOGIC_MACRO .lib stubs) survive — that's intentional, downstream
# synth maps cells to them.
#
# This runs BEFORE blackboxing kept modules so the kept-module bodies
# outside X's tree are pruned in this single step. If we blackboxed first
# they would become library blackboxes and survive the hierarchy pass
# (the contamination that motivated the earlier "selective delete" hack).
hierarchy -check -top $canonical_design

# Step 2: blackbox kept-module children that survive inside X's tree, so
# the partition boundary is preserved (each kept module is its own synth
# partition; the slice shouldn't pull in their bodies). `catch` silently
# skips names that aren't in X's call tree — they were pruned in step 1.
foreach m $::env(MODULE_BLACKBOXES) {
    set canonical [resolve_canonical $m $rtlil_modules]
    catch { blackbox $canonical }
}

opt_clean -purge

# Step 3: strip volatile attributes that vary across runs but don't
# affect downstream synthesis correctness:
#
#  - `src`: file path + line number, shifts when upstream files edit.
#    Stripped by ORFS canonicalize too when SYNTH_REPEATABLE_BUILD=1.
#  - `area` (module-level) + `capacitance` (wire-level): come from the
#    .lib characterisation of SHARED_LOGIC_MACRO blackboxes. The macro
#    PnR is non-deterministic at the picosecond / nanometre level, so
#    these values drift between runs even when the macro's RTL is
#    byte-identical. Downstream synth.tcl re-reads the .lib via
#    LIB_FILES, so dropping the embedded values from the .rtlil is safe.
#
# SYNTH_REPEATABLE_BUILD is forced to "1" by the parallel-synth Bazel
# action, even for a design that sets 0, because byte-stability IS this
# action's reason for existing.
if { $::env(SYNTH_REPEATABLE_BUILD) } {
    # The `=*` selection includes blackbox modules; default `*` skips
    # them, which is wrong here because the SHARED_LOGIC_MACRO .lib
    # stubs are
    # exactly the blackbox modules we need to scrub.
    setattr -unset src =*
    setattr -mod -unset src =*
    setattr -mod -unset area =*
    setattr -unset capacitance =*
    # Private names such as $procmux$1234 are numbered by Yosys's
    # whole-design counter, so a cell gained anywhere in the design
    # renumbers this slice. rename -src numbers them within their own
    # module instead, but with src unset it names them $<n> without
    # checking that the name is free: slang's private names include $2,
    # and the cell renamed onto it replaced the one that held it (a
    # counter lost its register; YosysHQ/yosys#6380, where log_assert is
    # compiled out). So every private name first gets a marker as its
    # src, rename -src gives it the public \canonical_slice$<n> that no
    # object holds, and the written slice below turns the marker back
    # into the private $<n>.
    # `yosys rename`: Tcl's own rename survives `yosys -import`.
    select -assert-none {=*/w:canonical_slice$*} {=*/c:canonical_slice$*}
    setattr -set src {"canonical_slice"} {w:$*} {c:$*}
    yosys rename -src
    setattr -unset src =*
}

# Persist the canonical name in a sidecar so synth_partition.sh can pass
# DESIGN_NAME=<canonical> to synth.tcl downstream. We deliberately do NOT
# rename the module to its bare name here: the downstream synth output
# (1_2_yosys.v) feeds OpenROAD, whose macro placement and parent-netlist
# references use canonical (slang-elaborated) names. Renaming would
# desync the netlist module names from the parent's instance references.
set fp [open $::env(MODULE_NAME_OUT) w]
puts $fp $canonical_design
close $fp

# A yosys that writes handles writes names with -readable, which the
# marker substitution below needs and which keeps the slice's text
# independent of the handle numbers the rest of the design took.
if {$rtlil_twines} {
    write_rtlil -readable $::env(MODULE_RTLIL_OUT)
} else {
    write_rtlil $::env(MODULE_RTLIL_OUT)
}

# The renamed objects become private again. The autoidx line is that
# whole-design counter. Nothing in the renamed slice depends on its
# value, and a later pass never generates a bare $<n>, so the line goes.
if { $::env(SYNTH_REPEATABLE_BUILD) } {
    set fp [open $::env(MODULE_RTLIL_OUT) r]
    set text [read $fp]
    close $fp
    regsub -all {\\canonical_slice\$([0-9]+)} $text {$\1} text
    regsub -line {^autoidx [0-9]+\n} $text {} text
    set fp [open $::env(MODULE_RTLIL_OUT) w]
    puts -nonewline $fp $text
    close $fp
}
