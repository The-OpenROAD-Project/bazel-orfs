"""
A repository rule to load a yaml file and convert it into a Starlark file.

Downloads yq to perform the YAML-to-JSON conversion, avoiding any
dependency on a locally installed Python or pyyaml.
"""

_YQ_VERSION = "4.52.4"

_YQ_SHA256 = {
    "linux_amd64": "0c4d965ea944b64b8fddaf7f27779ee3034e5693263786506ccd1c120f184e8c",
    "linux_arm64": "4c2cc022a129be5cc1187959bb4b09bebc7fb543c5837b93001c68f97ce39a5d",
    "darwin_amd64": "d72a75fe9953c707d395f653d90095b133675ddd61aa738e1ac9a73c6c05e8be",
    "darwin_arm64": "6bfa43a439936644d63c70308832390c8838290d064970eaada216219c218a13",
}

_VARIABLES_YAML = "flow/scripts/variables.yaml"

_RAW_URL = "https://raw.githubusercontent.com/The-OpenROAD-Project/OpenROAD-flow-scripts/{}/" + _VARIABLES_YAML

def _hunk_lengths(header):
    old, new = header.split(" ")[1:3]
    return [
        int(r.split(",")[1]) if "," in r else 1
        for r in (old[1:], new[1:])
    ]

def variables_yaml_hunks(text):
    """The parts of a patch that edit flow/scripts/variables.yaml.

    Args:
      text: a unified or git format-patch diff, possibly of many files.

    Returns:
      A single-file unified diff (empty when the patch does not touch the
      file): the ---/+++ header and each hunk, counted by its @@ line so
      that mail signatures and other files' sections never leak in.
    """
    lines = text.split("\n")
    out = []
    i = 0
    n = len(lines)
    for _ in range(n):
        if i >= n:
            break
        line = lines[i]
        if not (line.startswith("--- ") and i + 1 < n and lines[i + 1].startswith("+++ ")):
            i += 1
            continue
        keep = lines[i + 1].split("\t")[0].endswith("/" + _VARIABLES_YAML)
        if keep:
            out.extend([line, lines[i + 1]])
        i += 2
        for _ in range(n):
            if i >= n or not lines[i].startswith("@@ "):
                break
            old, new = _hunk_lengths(lines[i])
            if keep:
                out.append(lines[i])
            i += 1
            for _ in range(n):
                if (old <= 0 and new <= 0) or i >= n:
                    break
                body = lines[i]
                tag = body[:1]
                if tag == "-":
                    old -= 1
                elif tag == "+":
                    new -= 1
                elif tag != "\\":
                    old -= 1
                    new -= 1
                if keep:
                    out.append(body)
                i += 1
            if i < n and lines[i].startswith("\\"):
                if keep:
                    out.append(lines[i])
                i += 1
    return "\n".join(out) + "\n" if out else ""

def _variables_yaml(repository_ctx):
    """flow/scripts/variables.yaml as @orfs has it after its patches.

    Reading it through @orfs costs the ORFS tarball: hundreds of MB to
    decompress and a GB to extract, on every change to an ORFS patch,
    for every query that loads a flow. The file alone at the pinned
    commit, with the patches' hunks on it, is the same text.
    """
    attr = repository_ctx.attr
    if attr.commit:
        yaml = repository_ctx.path(_VARIABLES_YAML)
        fetched = repository_ctx.download(
            url = _RAW_URL.format(attr.commit),
            output = yaml,
            allow_fail = True,
        )
        if fetched.success:
            for i, patch in enumerate(attr.patches):
                hunks = variables_yaml_hunks(repository_ctx.read(patch))
                if hunks:
                    name = "variables.{}.patch".format(i)
                    repository_ctx.file(name, hunks)
                    repository_ctx.patch(name, strip = 1)
                    repository_ctx.delete(name)
            repository_ctx.file("variables.yaml", repository_ctx.read(yaml), executable = False)
            return yaml
        repository_ctx.delete(yaml)

    yaml_file = repository_ctx.path(attr.src)

    # yq reads the file, not bazel, so nothing records it as an input: a
    # carried patch that edits variables.yaml would leave this repository
    # with the stages of the yaml it was first made from.
    repository_ctx.watch(yaml_file)
    repository_ctx.symlink(yaml_file, "variables.yaml")
    return yaml_file

def _load_json_file_impl(repository_ctx):
    os_name = repository_ctx.os.name
    if "linux" in os_name:
        yq_os = "linux"
    elif "mac" in os_name:
        yq_os = "darwin"
    else:
        fail("Unsupported OS for yq download: {}".format(os_name))

    arch = repository_ctx.os.arch
    if arch == "amd64" or arch == "x86_64":
        yq_arch = "amd64"
    elif arch == "aarch64" or arch == "arm64":
        yq_arch = "arm64"
    else:
        fail("Unsupported architecture for yq download: {}".format(arch))

    platform_key = "{}_{}".format(yq_os, yq_arch)
    sha256 = _YQ_SHA256.get(platform_key)
    if not sha256:
        fail("No yq SHA256 for platform: {}".format(platform_key))

    repository_ctx.download(
        url = "https://github.com/mikefarah/yq/releases/download/v{}/yq_{}_{}".format(
            _YQ_VERSION,
            yq_os,
            yq_arch,
        ),
        output = "yq",
        executable = True,
        sha256 = sha256,
    )

    yaml_file = _variables_yaml(repository_ctx)
    result = repository_ctx.execute(["./yq", "-o", "json", ".", str(yaml_file)])
    if result.return_code != 0:
        fail("Failed to convert yaml to json: {}".format(result.stderr))

    json_data = json.decode(result.stdout)

    # Strip "description" fields to reduce size
    cleaned = {
        k: {field: val for field, val in v.items() if field != "description"}
        for k, v in json_data.items()
    }

    repository_ctx.file("json.bzl", "orfs_variable_metadata = " + repr(cleaned))
    repository_ctx.file("BUILD", 'exports_files(["yq", "variables.yaml"])\n')

load_json_file = repository_rule(
    implementation = _load_json_file_impl,
    attrs = {
        "commit": attr.string(
            doc = "ORFS commit whose flow/scripts/variables.yaml is " +
                  "fetched on its own, without the ORFS tarball.",
        ),
        "patches": attr.label_list(
            doc = "The ORFS patches, in the order @orfs applies them. " +
                  "Only their hunks on flow/scripts/variables.yaml apply.",
        ),
        "src": attr.label(
            allow_single_file = True,
            doc = "variables.yaml to read as is. Used when `commit` is " +
                  "empty or its file cannot be fetched.",
        ),
    },
)
