"""Macro to create orfs_flow() targets from parsed config.mk data.

Call orfs_design() from a design's BUILD.bazel to auto-generate
orfs_flow() targets based on the design's config.mk:

    load("@orfs_designs//:designs.bzl", "orfs_design")
    orfs_design(config = "config.mk")

The orfs_designs repository rule (designs.bzl) must be instantiated
first to parse all config.mk files and generate the DESIGNS dict.
"""

load(
    "//private:flow.bzl",
    "orfs_flow",
)
load(
    "//private:stages.bzl",
    "keep_modules",
)

# A SYNTH_VERILOG_SURGERY script's Verilog sits in the directory beside it
# named after it: asap7/cva6's surgery.py reads surgery/. design()
# (export_design_files) declares <stem><suffix> over that directory in the
# script's package, empty when there is none.
SURGERY_RESOURCES_SUFFIX = "_resources"

def _surgery_resources(sources):
    """The <stem>_resources filegroup of each SYNTH_VERILOG_SURGERY script.

    Staged with synthesis, so the script finds the files it reads beside
    itself in the sandbox, as it does in an ORFS checkout.
    """
    labels = []
    for script in sources.get("SYNTH_VERILOG_SURGERY", []):
        if not script.endswith(".py"):
            fail("SYNTH_VERILOG_SURGERY %r: not a .py script" % script)
        labels.append(script[:-len(".py")] + SURGERY_RESOURCES_SUFFIX)
    return labels

def _convert_sources(sources, pkg):
    """Convert absolute source labels to relative when in the current package.

    Filters out unresolvable labels (unresolved Make variables, invalid paths).
    """
    result = {}
    for var, labels in sources.items():
        converted = []
        for label in labels:
            # Skip unresolved Make variables
            if "$(" in label or "${" in label:
                continue

            # Skip invalid paths like //./
            if "//." in label:
                continue

            # Platform paths (fakeram lef/lib) are needed by the flow
            # Skip partial patterns and directory refs
            if "*" in label or "))" in label:
                continue

            # Skip empty targets (trailing colon with no name)
            if label.endswith(":"):
                continue
            if label.startswith("//" + pkg + ":"):
                label = ":" + label.split(":")[1]
            converted.append(label)
        if converted:
            result[var] = converted
    return result

def orfs_design(name = None, config = "config.mk", platform = None, design = None, designs = None, user_arguments = [], user_sources = [], user_stages = {}, local_arguments = [], extra = None, visibility = None, block_abstract_stage = None, quick_pins = False, canon_blackbox_macros = [], block_mock_area = None, verilog_slices = None):  # buildifier: disable=unused-variable
    """Create orfs_flow() targets for a design based on its parsed config.mk.

    Usage:

        load("@orfs_designs//:designs.bzl", "orfs_design")
        orfs_design(config = "config.mk")

    The platform and design are auto-detected from the package path
    (flow/designs/<platform>/<design>/).

    Args:
        name: Unused, required by Bazel macro convention.
        config: The config.mk file that drives this design.  Makes the
            BUILD file self-documenting about what configures the build.
        platform: Override platform (default: from package path).
        design: Override design nickname (default: from package path).
        designs: The DESIGNS dict from the orfs_designs repository rule.
            Supplied automatically by the generated wrapper in
            @orfs_designs//:designs.bzl.
        user_arguments: List of variable names from config.mk that are
            project-specific (read by user-supplied .tcl/.mk, not by
            ORFS itself, e.g. FP_PDN_RAIL_OFFSET in a custom pdn.cfg).
            Routed through orfs_flow(user_arguments=...) to bypass the
            variables.yaml validator instead of being checked as known
            ORFS arguments.
        user_sources: List of source-typed variable names (vars in
            SOURCE_VARS) that are project-specific path hooks read only
            by user-supplied .tcl/.mk, not by ORFS itself (e.g. a
            per-design extra-SDC hook source'd from the design's own
            io.tcl). Routed through orfs_flow(user_sources=...) so the
            file is still staged into the sandbox, but the variable
            name bypasses the variables.yaml validator.
        user_stages: additive sidecar scoping user_arguments/user_sources
            variables to the stages that read them, e.g.
            {"MY_HOOK": ["floorplan"]}. Unlisted user variables keep the
            default kept-in-every-stage behavior; scoping a user source
            stops its file edits from re-running stages that never read
            it. Routed through orfs_flow(user_stages=...).
        visibility: visibility for the generated flow targets. Defaults to
            package-private, which is right for a design consumed only
            within its own repository. A consumer that drives designs from
            another module needs them visible: command-line targets ignore
            visibility, but a dependency edge -- a build_test over a
            design's <design>_final, say -- does not.
        local_arguments: List of variable names that are only used for
            $(VAR) expansion within the same config.mk and are not read
            by ORFS or by any user .tcl/.mk (e.g. VERILOG_FILES_BLACKBOX,
            which appears verbatim inside VERILOG_FILES). These are
            dropped entirely before orfs_flow() is invoked — neither
            validated against variables.yaml nor exposed as env vars.
        block_abstract_stage: the stage each BLOCKS= sub-macro is
            abstracted from. Default None keeps ORFS's own answer, the
            block's 6_final. "place" gives the parent a mock abstract
            with the block's pins and outline before the block has run
            CTS or route -- the fast-turnaround setting for a parent
            that is itself the bottleneck; see docs/customize.md.
        quick_pins: forwarded to orfs_flow(quick_pins=...) for the design
            and for each of its BLOCKS: skip `global_placement -skip_io`
            and place pins directly. RTL exploration only.
        block_mock_area: forwarded to orfs_flow(mock_area=...) for each of
            its BLOCKS: the parent floorplans with a mocked outline of the
            block, its pins on a die scaled by this factor, or fitted to
            the pins with "pins" (see mock_area.tcl), while timing and
            power still come from the block's own abstract. A dict maps
            block names to their own value; a block not named keeps its
            real outline. Turnaround only: the parent's wires are as long
            as the mock, not the block.
        verilog_slices: forwarded to orfs_flow() for the design and each
            of its BLOCKS= sub-macros.
        canon_blackbox_macros: forwarded to orfs_flow(): module names to
            blackbox at canonicalization so the parent's partition
            synthesis does not wait for those macros' place-and-route.
        extra: optional callable invoked after the real flow with the
            fully-processed design data (name, platform, verilog_files,
            arguments, user_arguments, sources, user_sources, user_stages,
            macros, stage_data, tags) so callers can attach additional
            per-design targets (extra flow variants, reporting targets)
            without orfs_design knowing their policy.
    """
    if designs == None:
        fail("orfs_design() requires designs: load orfs_design from @orfs_designs//:designs.bzl")

    # Validate that the config file exists in this package
    if not native.glob([config], allow_empty = True):
        fail("orfs_design(): config file %s not found in %s" % (config, native.package_name()))

    # Create filegroups for design files so they are accessible to
    # orfs_flow() rules without using exports_files().
    existing_rules = native.existing_rules()
    for fg_name, fg_glob in [
        # *.memories: ADDITIONAL_MEMORIES entries (AUTO_MEMORIES), which
        # live beside config.mk in the design directory.
        ("design_config", ["*.mk", "*.sdc", "*.json", "*.cfg", "*.tcl", "*.def", "*.memories"]),
        ("lef", ["*.lef"]),
        ("lib", ["*.lib"]),
        ("gds", ["*.gds.gz"]),
        ("verilog", ["*.v", "*.sv"]),
    ]:
        if fg_name not in existing_rules:
            srcs = native.glob(fg_glob, allow_empty = True)
            if srcs:
                native.filegroup(
                    name = fg_name,
                    srcs = srcs,
                    visibility = ["//visibility:public"],
                )

    pkg = native.package_name()  # e.g., "flow/designs/asap7/gcd"

    # Derive the DESIGNS lookup key from the package path. For block
    # sub-packages like "flow/designs/asap7/parent/block", the resulting
    # key won't match any DESIGNS entry, so orfs_design() becomes a no-op
    # (block targets are created by the parent's _create_block_targets()).
    prefix = "flow/designs/"
    if platform or design:
        # Explicit overrides — fall back to positional extraction
        parts = pkg.split("/")
        if not platform and len(parts) >= 3:
            platform = parts[2]
        if not design and len(parts) >= 4:
            design = parts[3]
        key = "%s/%s" % (platform, design)
    elif pkg.startswith(prefix):
        key = pkg[len(prefix):]
    else:
        # A designs tree somewhere other than flow/designs/ -- which is
        # what a consumer driving its own designs from this repository
        # has, and what orfs_designs()'s designs_dir attribute exists to
        # allow. The key is the last two path components, the same rule
        # the floorplan derivation in design_dsl.bzl already uses, so the
        # two agree at any depth.
        parts = pkg.split("/")
        if len(parts) < 2:
            return
        key = parts[-2] + "/" + parts[-1]

    if key not in designs:
        # Platform/design not in the parsed config set — skip silently.
        # This happens for platforms not listed in MODULE.bazel, when
        # the directory name doesn't match the DESIGN_NICKNAME in config.mk,
        # or for block sub-packages (handled by the parent design).
        return

    config = designs[key]
    platform = config["platform"]
    name = config["name"]

    # Design directory name — used for block key construction in
    # _create_block_targets().  Derived from the key after the platform prefix.
    design = key[len(platform) + 1:] if key.startswith(platform + "/") else key
    sources = _convert_sources(config["sources"], pkg)

    # tags = ["manual"] keeps ORFS's designs out of wildcard builds
    # (bazel build //...); each can still be built explicitly.
    tags = ["manual"]

    # Filter verilog_files: skip include directories; an entry that is no
    # label fails this design's targets at analysis
    verilog_files = filter_verilog_files(
        config["verilog_files"],
        design = config["name"],
    )

    # Collect extra data dependencies for VERILOG_INCLUDE_DIRS and the
    # SYNTH_VERILOG_SURGERY scripts' own files
    extra_data = _collect_include_dirs(config["arguments"]) + _surgery_resources(sources)

    # Handle BLOCKS: create sub-macro orfs_flow() targets
    macros = _create_block_targets(
        config,
        designs,
        platform,
        design,
        pkg,
        tags,
        abstract_stage = block_abstract_stage or _BLOCK_ABSTRACT_STAGE,
        user_arguments = user_arguments,
        user_sources = user_sources,
        user_stages = user_stages,
        local_arguments = local_arguments,
        quick_pins = quick_pins,
        block_mock_area = block_mock_area,
        verilog_slices = verilog_slices,
        visibility = visibility,
    )

    # Real flow — uses Docker image with real OpenROAD/Yosys
    arguments = dict(config["arguments"])

    user_args, user_srcs = _split_user_vars(
        arguments,
        sources,
        user_arguments,
        user_sources,
        local_arguments,
    )

    # Default SYNTH_NUM_PARTITIONS to a static value so that the action graph
    # is identical across machines and remote cache hits are possible.
    if arguments.get("SYNTH_HIERARCHICAL") == "1":
        # No SYNTH_KEEP_MODULES is discovery mode: synth_keep.tcl finds the
        # kept modules inside a build action and the partitions read the
        # global keep checkpoint. It works; what a pinned list adds is a
        # per-module cache barrier (rules.bzl declares one slice action per
        # name, which needs the names at analysis time). That is a
        # performance choice for the design's owner, documented in
        # docs/customize.md, not something to print at every load of the
        # package -- twenty ORFS designs are in this mode, and a
        # load-time note for a working configuration is noise.
        kept = keep_modules(arguments)

        if "SYNTH_NUM_PARTITIONS" not in arguments:
            # One partition per pinned module; a static 32 in discovery
            # mode, where the count cannot follow a list that does not
            # exist yet. Static so the action graph is the same on every
            # machine (18cf9af).
            arguments["SYNTH_NUM_PARTITIONS"] = str(len(kept)) if kept else "32"

    orfs_flow(
        name = name,
        verilog_files = verilog_files,
        pdk = "//flow:" + platform,
        arguments = arguments,
        user_arguments = user_args,
        sources = sources,
        user_sources = user_srcs,
        user_stages = user_stages,
        macros = macros if macros else [],
        canon_blackbox_macros = canon_blackbox_macros,
        verilog_slices = verilog_slices,
        quick_pins = quick_pins,
        stage_data = {"synth": extra_data} if extra_data else {},
        tags = tags,
        visibility = visibility,
        yosys_frontend_reason = vhdl_frontend_reason(verilog_files),
    )

    # Caller extension hook: invoked with the fully-processed design data
    # (labels converted, local/user arguments routed) so consumers can
    # attach additional per-design targets — e.g. ORFS's OpenROAD-SYN
    # status flows — without teaching orfs_design about their policy.
    if extra:
        extra(
            name = name,
            platform = platform,
            verilog_files = verilog_files,
            arguments = arguments,
            user_arguments = user_args,
            sources = sources,
            user_sources = user_srcs,
            user_stages = user_stages,
            macros = macros if macros else [],
            stage_data = {"synth": extra_data} if extra_data else {},
            tags = tags,
        )

    # FLOW_VARIANT: each variant the config.mk selects with
    # `ifeq ($(FLOW_VARIANT),<variant>)` is the design's flow under that
    # variant, <name>_<variant>_<stage>, as make builds it on
    # `make FLOW_VARIANT=<variant>`.
    for variant, variant_config in config.get("variants", {}).items():
        _variant_flow(
            name,
            platform,
            pkg,
            variant,
            variant_config,
            tags = tags,
            user_arguments = user_arguments,
            user_sources = user_sources,
            user_stages = user_stages,
            local_arguments = local_arguments,
            visibility = visibility,
            verilog_slices = verilog_slices,
        )

def _variant_flow(name, platform, pkg, variant, config, tags, user_arguments, user_sources, user_stages, local_arguments, visibility, verilog_slices = None):
    """One FLOW_VARIANT of a design: its config.mk as make reads it with
    FLOW_VARIANT set, which may name another top module."""
    sources = _convert_sources(config["sources"], pkg)
    arguments = dict(config["arguments"])
    extra_data = _collect_include_dirs(arguments) + _surgery_resources(sources)
    user_args, user_srcs = _split_user_vars(
        arguments,
        sources,
        user_arguments,
        user_sources,
        local_arguments,
    )
    if arguments.get("SYNTH_HIERARCHICAL") == "1" and "SYNTH_NUM_PARTITIONS" not in arguments:
        kept = keep_modules(arguments)
        arguments["SYNTH_NUM_PARTITIONS"] = str(len(kept)) if kept else "32"
    verilog_files = filter_verilog_files(config["verilog_files"], design = name)
    orfs_flow(
        name = name,
        top = config["name"],
        variant = variant,
        verilog_files = verilog_files,
        pdk = "//flow:" + platform,
        arguments = arguments,
        user_arguments = user_args,
        sources = sources,
        user_sources = user_srcs,
        user_stages = user_stages,
        stage_data = {"synth": extra_data} if extra_data else {},
        tags = tags,
        visibility = visibility,
        verilog_slices = verilog_slices,
        yosys_frontend_reason = vhdl_frontend_reason(verilog_files),
    )

def vhdl_frontend_reason(verilog_files):
    """yosys_frontend_reason for a config.mk design whose sources are VHDL.

    slang reads SystemVerilog only, so a design with a .vhd or .vhdl
    source cannot take the slang default; its config.mk names the
    frontend that can (ORFS's asap7/hello-vhdl sets verific). The reason
    is derived from the sources rather than granted to every config.mk,
    so a SystemVerilog design that sets another frontend is still
    refused by orfs_flow().

    Args:
        verilog_files: the design's VERILOG_FILES labels.

    Returns:
        the reason, or None when no source is VHDL.
    """
    vhdl = [f for f in verilog_files if f.endswith(".vhd") or f.endswith(".vhdl")]
    if not vhdl:
        return None
    return "VHDL sources (%s): slang reads SystemVerilog only" % ", ".join(vhdl)

def _unlabelable_verilog_files_impl(ctx):
    fail(ctx.attr.message)

unlabelable_verilog_files = rule(
    implementation = _unlabelable_verilog_files_impl,
    doc = "Fails analysis with `message`: a design's VERILOG_FILES entries " +
          "that could not be made into labels (filter_verilog_files).",
    attrs = {"message": attr.string(mandatory = True)},
)

def filter_verilog_files(raw_verilog_files, design, skip_include = True):
    """A design's verilog_files: labels kept, include directories skipped.

    An entry the config.mk parser could not turn into a label (an
    unresolved make variable, a wildcard, a label bazel cannot use) is
    not dropped. Dropped, it lost a real source file and the failure
    surfaced far away: the design elaborated without it and yosys or
    OpenROAD-SYN reported an undefined module, with nothing pointing
    back here. asap7's swerv_wrapper listed its clock-gate model as
    $(CLKGATE_MAP_FILE) and lost it exactly this way.

    Instead `<design>_unlabelable_verilog_files`, a target that fails
    analysis listing the entries, joins the verilog files, so every
    target of this design fails with that message while the package
    still loads and its other designs build.

    Args:
      raw_verilog_files: VERILOG_FILES as the config.mk parser gives it.
      design: the flow's name, which names the failing target.
      skip_include: drop include-directory entries, a deliberate
        exclusion rather than a loss.

    Returns:
      The verilog_files for orfs_flow().
    """
    verilog_files = []
    unlabelable = []
    for vf in raw_verilog_files:
        if "$(" in vf or "${" in vf or "*" in vf or "))" in vf:
            unlabelable.append((vf, "unresolved make variable or wildcard"))
            continue
        if "//." in vf or vf.endswith(":"):
            unlabelable.append((vf, "not a usable bazel label"))
            continue
        if skip_include and (vf.endswith(":include") or "/include" in vf.split(":")[-1]):
            continue
        verilog_files.append(vf)

    if unlabelable:
        name = design + "_unlabelable_verilog_files"
        unlabelable_verilog_files(
            name = name,
            message = ("%s: %d VERILOG_FILES entr%s could not be made into labels:\n%s\n" +
                       "Spell the path out in config.mk.") % (
                design,
                len(unlabelable),
                "y" if len(unlabelable) == 1 else "ies",
                "\n".join(["  %s (%s)" % (vf, why) for vf, why in unlabelable]),
            ),
            tags = ["manual"],
        )
        verilog_files.append(":" + name)

    return verilog_files

def _collect_include_dirs(arguments):
    """Collect extra data dependencies for VERILOG_INCLUDE_DIRS.

    An include directory is normally a package of this repository
    carrying a files("include") group, so the data dependency is
    `//<dir>:include`.

    A directory under external/ is not: it lives inside a fetched
    archive, where the path is bazel's own and there is no package to
    name. Synthesising a label for it produced "no such package
    'external/...'" at analysis time, which reads as a missing BUILD
    file rather than as what it is. Such a directory is skipped here and
    its files have to reach the sandbox through whatever declares them --
    an archive's own filegroup in VERILOG_FILES, typically.
    """
    extra_data = []
    include_dirs = arguments.get("VERILOG_INCLUDE_DIRS", "")
    for inc_dir in include_dirs.replace("\t", " ").split(" "):
        inc_dir = inc_dir.strip().rstrip("/")
        if inc_dir and not inc_dir.startswith("external/"):
            extra_data.append("//" + inc_dir + ":include")
    return extra_data

# ORFS's flow/Makefile builds a BLOCKS sub-macro all the way to
# `finish` -- `generate_abstract` depends on 6_final.gds/.def/.v/.sdc --
# and no ORFS design sets ABSTRACT_SOURCE, so make always abstracts a
# block from 6_final.  orfs_flow()'s own default is the same ("final"),
# so blocks simply take it.
#
# It used to be pinned to "cts" here, which is a real divergence and not
# just a speed trade: a post-CTS abstract's .lef carries no
# detail-route geometry and its .lib no post-route parasitics, so the
# parent saw macro timing and blockages ORFS CI never measured.
#
# It does not fix ADDITIONAL_GDS, which make also derives from a block's
# 6_final: a .gds comes from a separate orfs_gds target that orfs_flow()
# does not instantiate, so a block macro has no .gds to forward
# whatever stage it stops at.  See TESTING.md, "BLOCKS= caveat".
#
# A design that wants the cheaper abstract can still say so: BUILD-level
# orfs_flow(abstract_stage = ...) is unaffected by this default, and
# ORFS's own ABSTRACT_SOURCE reaches generate_abstract as ever.
_BLOCK_ABSTRACT_STAGE = "final"

def _split_user_vars(arguments, sources, user_arguments, user_sources, local_arguments):
    """Take the caller-flagged variables out of a parsed config's dicts.

    Mutates `arguments` and `sources` in place and returns the
    (user_args, user_srcs) dicts orfs_flow() takes. Shared by the parent
    design and its BLOCKS= sub-macros: a block's config.mk may read the
    same project-private knobs (a macro placer's settings, say), and they
    have to bypass the variables.yaml validator there too.
    """

    # Drop caller-flagged local helper vars used only via $(VAR)
    # expansion within the same config.mk (e.g. VERILOG_FILES_BLACKBOX).
    # They must not reach orfs_flow — they would either fail validation
    # or be exposed as noise env vars. The config.mk parser may classify
    # such helpers as either arguments or sources (e.g. when they expand
    # to file globs), so drop from both.
    for var in local_arguments:
        arguments.pop(var, None)
        sources.pop(var, None)

    # Move caller-flagged design-specific knobs out of arguments and into
    # user_arguments so they bypass the variables.yaml validator.
    user_args = {}
    for var in user_arguments:
        if var in arguments:
            user_args[var] = arguments.pop(var)

    # Same idea for source-typed (path-label) project-specific knobs:
    # variables that are in SOURCE_VARS (so the parser staged the path
    # as a label) but are read only by user .tcl/.mk and have no
    # variables.yaml entry.
    user_srcs = {}
    for var in user_sources:
        if var in sources:
            user_srcs[var] = sources.pop(var)
        elif var in arguments:
            # config_mk_parser decides source-ness by variable name, so a
            # project-private path hook it has never heard of arrives as
            # an argument -- where it then fails validation as an unknown
            # ORFS variable, whatever its value looks like. user_sources
            # is the caller saying it is a source, which is exactly the
            # case the attribute exists for, so honour it here too. The
            # value is a whitespace-separated label list, like any other
            # source var.
            user_srcs[var] = [
                label
                for label in arguments.pop(var).replace("\t", " ").split(" ")
                if label
            ]
    return user_args, user_srcs

def _block_mock_area(block_mock_area, block_name):
    """The mock_area a BLOCKS= flow gets: one value for all, or per block."""
    if type(block_mock_area) == "dict":
        return block_mock_area.get(block_name, None)
    return block_mock_area

def _create_block_targets(config, designs, platform, design, pkg, tags, abstract_stage = _BLOCK_ABSTRACT_STAGE, user_arguments = [], user_sources = [], user_stages = {}, local_arguments = [], quick_pins = False, block_mock_area = None, visibility = None, verilog_slices = None):
    """Create sub-macro orfs_flow() targets for BLOCKS.

    The blocks' flows get the design's visibility: a consumer that
    builds the parent with its own arguments needs the blocks'
    abstracts as macros.

    Returns:
        The blocks' abstracts, as macros for the parent.
    """
    macros = []
    for block_name in config.get("blocks", []):
        block_key = "%s/%s" % (platform, "%s_%s" % (design, block_name))

        block_config = designs.get(block_key)
        if not block_config:
            continue

        block_verilog = filter_verilog_files(
            block_config["verilog_files"],
            design = block_config["name"],
            skip_include = False,
        )
        block_sources = _convert_sources(block_config["sources"], pkg)
        block_arguments = dict(block_config["arguments"])
        block_user_args, block_user_srcs = _split_user_vars(
            block_arguments,
            block_sources,
            user_arguments,
            user_sources,
            local_arguments,
        )

        # Only the stage scopes for variables this block actually sets:
        # orfs_flow() refuses a user_stages entry for a variable it was
        # not given, and a block reads whichever subset of the parent's
        # knobs its own config.mk names.
        block_user_stages = {
            var: stages
            for var, stages in user_stages.items()
            if var in block_user_args or var in block_user_srcs
        }

        block_data = _surgery_resources(block_sources)
        orfs_flow(
            mock_area = _block_mock_area(block_mock_area, block_config["name"]),
            name = block_config["name"],
            abstract_stage = abstract_stage,
            verilog_files = block_verilog,
            pdk = "//flow:" + platform,
            arguments = block_arguments,
            user_arguments = block_user_args,
            sources = block_sources,
            user_sources = block_user_srcs,
            user_stages = block_user_stages,
            quick_pins = quick_pins,
            verilog_slices = verilog_slices,
            stage_data = {"synth": block_data} if block_data else {},
            tags = tags,
            visibility = visibility,
        )
        macros.append(":%s_generate_abstract" % block_config["name"])

    return macros
