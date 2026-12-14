---
name: odb-to-cpp
description: >-
  Converts an .odb into a C++ header that rebuilds the design with odb API calls, turning a
  whittled .odb into a self-contained C++ unit test with no LEF, DEF or liberty files. Use when
  a reproducer for an OpenROAD bug should become a fast gtest.
---

> **Repo**: Run from the bazel-orfs root. `tools/odb_to_cpp/gen_cpp_from_odb.tcl` is here; `whittle.py` and the unit test live in an OpenROAD clone in `tmp/OpenROAD`. `bazelisk run` changes directory, so give it absolute paths.

Convert an .odb file into a C++ header that reconstructs the design using odb API calls.

ARGUMENTS: $ARGUMENTS

## Usage

```bash
bazelisk run @openroad//:openroad -- -no_init -threads 1 -exit \
  $(pwd)/tools/odb_to_cpp/gen_cpp_from_odb.tcl $(realpath <input.odb>) $(pwd)/<output.h>
```

Generates a C++ header file containing an inline function `gen::buildDesign(odb::dbDatabase* db)`
that reconstructs the ODB design programmatically. The output compiles with only `//openroad/odb`
and `//openroad/utl` deps — no LEF, DEF, LIB, or binary files needed.

## What it generates

- Tech layers (routing, cut, masterslice) with directions
- Library with cell masters, pins (MTerms) with IO/signal types
- Site definition
- Chip, block, die area
- All instances with placement
- All nets with ITerms and BTerms connected

## What it does NOT generate (yet)

- Pin geometry (shapes/boxes on layers)
- Track grids
- Routing (wires, vias)
- Timing constraints (SDC)
- Liberty timing data
- Rows

## Workflow for creating a C++ unit test from an .odb reproducer

1. Whittle the .odb to minimize the design:
   ```bash
   python3 tmp/OpenROAD/etc/whittle.py \
     --base_db_path input.odb --error_string "ERROR_STRING" \
     --step "openroad -no_init -threads 1 -exit bug.tcl" \
     --persistence 3 --use_stdout --dump_def
   ```

2. Generate C++ from the whittled .odb:
   ```bash
   bazelisk run @openroad//:openroad -- -no_init -threads 1 -exit \
     $(pwd)/tools/odb_to_cpp/gen_cpp_from_odb.tcl $(realpath whittled.odb) $(pwd)/generated_design.h
   ```

3. Write a C++ test that includes the generated header:
   ```cpp
   #include "generated_design.h"
   #include "gtest/gtest.h"
   #include "odb/db.h"

   struct DbDeleter {
     void operator()(odb::dbDatabase* db) { odb::dbDatabase::destroy(db); }
   };

   TEST(MyTest, ReproducesBug) {
     std::unique_ptr<odb::dbDatabase, DbDeleter> db(odb::dbDatabase::create());
     gen::buildDesign(db.get());
     // ... call the function that triggers the bug
   }
   ```

4. Add a cc_test target with minimal deps:
   ```starlark
   cc_test(
       name = "my_test",
       srcs = ["MyTest.cpp", "generated_design.h"],
       deps = ["//openroad/odb", "//openroad/utl", "@googletest//:gtest", "@googletest//:gtest_main"],
   )
   ```

5. Iterate: the test compiles in ~6 seconds.

## Important: dbDatabase lifetime

`dbDatabase::create()` allocates from a pool. Plain `delete` crashes.
Always use `dbDatabase::destroy()` or a custom deleter (see example above).
The test fixture in `openroad/tst/` uses `utl::UniquePtrWithDeleter` for the same reason.
