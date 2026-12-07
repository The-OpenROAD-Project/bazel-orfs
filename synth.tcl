#
# Extracts and returns module names from Verilog file
#
proc get_module_names { file_path } {
  set module_list [list]
  if { [catch { set fid [open $file_path r] } err] } {
    error "Failed to open file $file_path: $err"
  }

  set regex {^[ \t]*module[ \t]+([A-Za-z_$][A-Za-z0-9_$]*)}

  while { [gets $fid line] >= 0 } {
    if { [regexp -nocase $regex $line match_all module_name] } {
      lappend module_list $module_name
    }
  }

  close $fid
  return $module_list
}

#
# Builds dfflegalize arg list
#
proc get_dfflegalize_args { file_path } {
  set legalize_args [list]
  set module_names [get_module_names $file_path]
  foreach module_name $module_names {
    lappend legalize_args -cell $module_name x
  }
  return $legalize_args
}

#
# Blackboxes the named modules of the loaded checkpoint. With strict set
# the checkpoint is the whole design, so every name must be in it: a name
# that is not is a typo or a stale list, an error listing them all. yosys's
# own `blackbox` only warns on a name that matches nothing. Without strict
# the checkpoint is one partition's slice of the design, which lacks the
# kept modules outside it, so a missing name is skipped
# (synth_partition.sh, SYNTH_BLACKBOXES_STRICT).
#
proc synth_blackbox_modules { names strict } {
  # =* lists the boxes too: a module blackboxed before this checkpoint
  # was written is in the design.
  set present [split [string trim [tee -q -s result.string select -list-mod =*]] "\n"]
  set missing [list]
  foreach m $names {
    if { [lsearch -exact $present $m] >= 0 } {
      blackbox $m
    } elseif { $strict } {
      lappend missing $m
    }
  }
  if { [llength $missing] > 0 } {
    error "SYNTH_BLACKBOXES names [llength $missing] module(s) not in the design\
 (typos, post-refactor renames, or wrong-design list): [join $missing {, }]"
  }
}

# synth_blackboxes_test.tcl sources this file for the procs above.
if { [info exists ::synth_procs_only] } {
  return
}

source $::env(SCRIPTS_DIR)/synth_preamble.tcl
if { [env_var_exists_and_non_empty SYNTH_CHECKPOINT] } {
  read_checkpoint $::env(SYNTH_CHECKPOINT)
} else {
  read_checkpoint $::env(RESULTS_DIR)/1_1_yosys_canonicalize.rtlil
}

# Blackbox modules before hierarchy check (used by parallel partition
# synthesis). synth_partition.sh hands its list over in a file, one name
# per line: a kept list of thousands of modules is over Linux's 128 KiB
# limit on one environment string.
set synth_blackboxes [env_var_or_empty SYNTH_BLACKBOXES]
if { [env_var_exists_and_non_empty SYNTH_BLACKBOXES_FILE] } {
  set fid [open $::env(SYNTH_BLACKBOXES_FILE) r]
  foreach m [split [read $fid] "\n"] {
    if { $m ne "" } {
      lappend synth_blackboxes $m
    }
  }
  close $fid
}
synth_blackbox_modules $synth_blackboxes $::env(SYNTH_BLACKBOXES_STRICT)

hierarchy -check -top $::env(DESIGN_NAME)

if { $::env(SYNTH_GUT) } {
  # /deletes all cells at the top level, which will quickly optimize away
  # everything else, including macros.
  delete $::env(DESIGN_NAME)/c:*
}

if { [env_var_exists_and_non_empty SYNTH_KEEP_MODULES] } {
  # In partition mode (blackboxes given) only the partition's top module
  # plus its own subhierarchy is present; the other kept modules are
  # blackboxed and won't be found. Skip the typo check there.
  set strict [expr { [llength $synth_blackboxes] == 0 }]
  set missing [list]
  foreach module $::env(SYNTH_KEEP_MODULES) {
    # rtlil::set_attr throws a clean Tcl error ("module not found") when the
    # module isn't in the elaborated design — caught silently here. Using
    # `select` instead would emit a "did not match any module" warning we
    # don't want on the happy path.
    if { [catch {rtlil::set_attr -mod $module keep_hierarchy 1}] && $strict } {
      lappend missing $module
    }
  }
  if { [llength $missing] > 0 } {
    error "SYNTH_KEEP_MODULES contains [llength $missing] module name(s) not present in the elaborated design (typos, post-refactor renames, or wrong-design list): [join $missing {, }]"
  }
}

if { [env_var_exists_and_non_empty SYNTH_HIER_SEPARATOR] } {
  scratchpad -set flatten.separator $::env(SYNTH_HIER_SEPARATOR)
}

set synth_full_args [env_var_or_empty SYNTH_ARGS]
if { [env_var_exists_and_non_empty SYNTH_OPERATIONS_ARGS] } {
  set synth_full_args [concat $synth_full_args $::env(SYNTH_OPERATIONS_ARGS)]
} else {
  set synth_full_args [concat $synth_full_args \
    "-extra-map $::env(FLOW_HOME)/platforms/common/lcu_kogge_stone.v"]
}
if { [env_var_exists_and_non_empty SYNTH_OPT_HIER] } {
  set synth_full_args [concat $synth_full_args -hieropt]
}

if { [env_var_exists_and_non_empty SYNTH_CHECKPOINT] && [env_var_exists_and_non_empty SYNTH_SKIP_KEEP] } {
  # Partition mode with SYNTH_KEEP_MODULES: checkpoint is canonical RTLIL
  # (no coarse synth done yet).  Run full coarse+fine synthesis, flattened.
  synth -flatten -run :fine {*}$synth_full_args
} elseif { [env_var_exists_and_non_empty SYNTH_CHECKPOINT] } {
  # Partition mode: checkpoint already has coarse synth + keep_hierarchy done.
  # Just flatten and continue.
  synth -flatten -run coarse:fine {*}$synth_full_args
} elseif { !$::env(SYNTH_HIERARCHICAL) } {
  # Perform standard coarse-level synthesis script, flatten right away
  synth -flatten -run :fine {*}$synth_full_args
} else {
  # Perform standard coarse-level synthesis script,
  # defer flattening until we have decided what hierarchy to keep
  synth -run :fine

  # Which modules to keep as hierarchy boundaries. The flow itself runs
  # ORFS's synth.tcl (@orfs//flow:scripts/synth.tcl); this copy is the
  # one the unit tests drive, kept in step with it. Mirrors ORFS's
  # synth.tcl: SYNTH_MINIMUM_KEEP_SIZE is the threshold in estimated
  # gates below which a module is flattened into its parent (asap7's
  # platform default is 1000; riscv32i sets 10000, coralnpu 40000).
  # e46fca0 dropped this on the theory that yosys's default keeps "all
  # substantial modules"; it does not -- with no threshold keep_hierarchy
  # marks every module, so riscv32i kept its 30-gate shifter (whose
  # `input signed` ports OpenSTA then rejects) and coralnpu kept 131
  # modules where ORFS keeps a handful. Diverging from ORFS here changes
  # the netlist every hierarchical ORFS design gets under bazel.
  #
  # convert_liberty_areas is a proc from ORFS's synth_preamble.tcl that
  # feeds liberty cell areas into the estimate; guarded so the block
  # also runs where the preamble is not sourced (the unit tests drive
  # these scripts on bare yosys), falling back to yosys's gate counts.
  if { [env_var_exists_and_non_empty SYNTH_MINIMUM_KEEP_SIZE] } {
    set ungroup_threshold $::env(SYNTH_MINIMUM_KEEP_SIZE)
    puts "Keep modules above estimated size of $ungroup_threshold gate equivalents"
    if { [info commands convert_liberty_areas] ne "" } {
      convert_liberty_areas
    }
    keep_hierarchy -min_cost $ungroup_threshold
  } else {
    keep_hierarchy
  }

  # Re-run coarse-level script, this time do pass -flatten
  synth -flatten -run coarse:fine {*}$synth_full_args
}


if { $::env(SYNTH_MOCK_LARGE_MEMORIES) } {
  memory_collect
  set select [tee -q -s result.string select -list t:\$mem_v2]
  set report_file [open $::env(REPORTS_DIR)/synth_mocked_memories.txt "w"]
  foreach path [split [string trim $select] "\n"] {
    set index [string first "/" $path]
    set module [string range $path 0 [expr { $index - 1 }]]
    set instance [string range $path [expr { $index + 1 }] end]

    set width [rtlil::get_param -uint $module $instance WIDTH]
    set size [rtlil::get_param -uint $module $instance SIZE]
    set nbits [expr { $width * $size }]
    puts "Memory $path has dimensions $size x $width = $nbits"
    if { $nbits > $::env(SYNTH_MEMORY_MAX_BITS) } {
      rtlil::set_param -uint $module $instance SIZE 1
      puts "Shrunk memory $path from $size rows to 1"
      puts -nonewline $report_file "$module:\n  width: $width\n  size: $size\n"
      if { $::env(SYNTH_KEEP_MOCKED_MEMORIES) } {
        select "${module}" "${module}\\$*"
        setattr -mod -set keep_hierarchy 1
        select -clear
      }
    }
  }
  close $report_file
}

json -o $::env(RESULTS_DIR)/mem.json
# Run report and check here so as to fail early if this synthesis run is doomed
exec -- $::env(PYTHON_EXE) $::env(SCRIPTS_DIR)/mem_dump.py \
  --max-bits $::env(SYNTH_MEMORY_MAX_BITS) $::env(RESULTS_DIR)/mem.json

if { [env_var_exists_and_non_empty SYNTH_RETIME_MODULES] } {
  # Each entry is a glob over the modules flattening left: the top and the
  # kept modules. A partition (SYNTH_CHECKPOINT) holds only its own, so
  # there an entry naming another partition's module is skipped, and the
  # orchestrator checks the entries against the whole design.
  set modules [split [string trim [tee -q -s result.string select -list-mod *]] "\n"]
  set retime [list]
  set unmatched [list]
  foreach pattern $::env(SYNTH_RETIME_MODULES) {
    if { [lsearch -glob $modules $pattern] >= 0 } {
      lappend retime $pattern
    } else {
      lappend unmatched $pattern
    }
  }
  if {
    [llength $unmatched] > 0
    && ![env_var_exists_and_non_empty SYNTH_CHECKPOINT]
  } {
    error "SYNTH_RETIME_MODULES: no module left after flattening (the top\
      and the kept modules) matches [join $unmatched {, }]; the slang\
      frontend names a kept module Name\$<path>, matched by Name*"
  }
  if { [llength $retime] > 0 } {
    select {*}$retime
    opt -fast -full
    memory_map
    opt -full
    techmap
    abc -dff -script $::env(SCRIPTS_DIR)/abc_retime.script
    select -clear
  }
}

if {
  [env_var_exists_and_non_empty SYNTH_WRAPPED_OPERATORS] ||
  [env_var_exists_and_non_empty SWAP_ARITH_OPERATORS]
} {
  source $::env(SCRIPTS_DIR)/synth_wrap_operators.tcl
} else {
  synth -top $::env(DESIGN_NAME) -run fine: {*}$synth_full_args
}

# Get rid of indigestibles
chformal -remove
delete t:\$print

# rename registers to have the verilog register name in its name
# of the form \regName$_DFF_P_. We should fix yosys to make it the reg name.
# At least this is predictable.
renames -wire

# Optimize the design
opt -purge

# Technology mapping of adders
if {
  [env_var_exists_and_non_empty ADDER_MAP_FILE] &&
  (
    (![env_var_exists_and_non_empty SYNTH_WRAPPED_OPERATORS] &&
      ![env_var_exists_and_non_empty SWAP_ARITH_OPERATORS]) ||
    (([env_var_exists_and_non_empty SYNTH_WRAPPED_OPERATORS] ||
        [env_var_exists_and_non_empty SWAP_ARITH_OPERATORS]) &&
      ![design_has_extracted_operators])
  )
} {
  # extract the full adders
  extract_fa
  # map full adders
  techmap -map $::env(ADDER_MAP_FILE)
  techmap
  # Quick optimization
  opt -fast -purge
}

# Technology mapping of latches
if { [env_var_exists_and_non_empty LATCH_MAP_FILE] } {
  techmap -map $::env(LATCH_MAP_FILE)
}

# Technology mapping of flip-flops
# dfflibmap only supports one liberty file
if { [env_var_exists_and_non_empty DFF_LIB_FILE] } {
  dfflibmap -liberty $::env(DFF_LIB_FILE) {*}$lib_dont_use_args
} elseif { [env_var_exists_and_non_empty DFF_MAP_FILE] } {
  set legalize_args [get_dfflegalize_args $::env(DFF_MAP_FILE)]
  dfflegalize {*}$legalize_args
  techmap -map $::env(DFF_MAP_FILE)
} else {
  dfflibmap {*}$lib_args {*}$lib_dont_use_args
}
opt

# Replace undef values with defined constants
setundef -zero

if {
  ![env_var_exists_and_non_empty SYNTH_WRAPPED_OPERATORS] &&
  ![env_var_exists_and_non_empty SWAP_ARITH_OPERATORS]
} {
  log_cmd abc {*}$abc_args
} else {
  scratchpad -set abc9.script $::env(SCRIPTS_DIR)/abc_speed_gia_only.script
  # crop out -script from arguments
  set abc_args [lrange $abc_args 2 end]
  log_cmd abc_new {*}$abc_args
  delete {t:$specify*}
}

# Splitting nets resolves unwanted compound assign statements in
# netlist (assign {..} = {..})
splitnets

# Remove unused cells and wires
opt_clean -purge

# Technology mapping of constant hi- and/or lo-drivers
hilomap -singleton \
  -hicell {*}$::env(TIEHI_CELL_AND_PORT) \
  -locell {*}$::env(TIELO_CELL_AND_PORT)

if { $::env(SYNTH_INSBUF) } {
  # Insert buffer cells for pass through wires
  insbuf -buf {*}$::env(MIN_BUF_CELL_AND_PORTS)
}

# Reports
tee -o $::env(REPORTS_DIR)/synth_check.txt check

tee -o $::env(REPORTS_DIR)/synth_stat.txt stat {*}$lib_args

# check the design is composed exclusively of target cells, and
# check for other problems
if {
  ![env_var_exists_and_non_empty SYNTH_WRAPPED_OPERATORS] &&
  ![env_var_exists_and_non_empty SWAP_ARITH_OPERATORS]
} {
  check -assert -mapped
} else {
  # Wrapped operator synthesis leaves around $buf cells which `check -mapped`
  # gets confused by, once Yosys#4931 is merged we can remove this branch and
  # always run `check -assert -mapped`
  check -assert
}

# Write synthesized design
write_verilog -nohex -nodec $::env(RESULTS_DIR)/1_2_yosys.v
