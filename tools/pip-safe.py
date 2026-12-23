"""pip wrapper: replaces tempfile.mkdtemp with an os.mkdir-based version.

The DSH sandbox blocks access to directories created by tempfile.mkdtemp
(even listdir/rmdir fail on them), which breaks pip's temp-based unpacking.
This wrapper patches tempfile BEFORE pip modules are imported, so pip's
internal tempdir creation uses plain os.mkdir directories instead.
"""
import os
import sys
import tempfile

_orig_mkdtemp = tempfile.mkdtemp


def _safe_mkdtemp(suffix="", prefix="tmp", dir=None, mode=0o700):
    if dir is None:
        dir = tempfile.gettempdir()
    dir = os.path.abspath(dir)
    candidates = tempfile._get_candidate_names()
    for _ in range(tempfile.TMP_MAX):
        name = next(candidates)
        path = os.path.join(dir, prefix + name + suffix)
        try:
            os.mkdir(path)
        except FileExistsError:
            continue
        return path
    raise FileExistsError("No usable temporary directory name found")


tempfile.mkdtemp = _safe_mkdtemp

# Also patch TemporaryDirectory's internal usage (it calls mkdtemp via module attr)
if hasattr(tempfile, "TemporaryDirectory"):
    pass  # TemporaryDirectory calls tempfile.mkdtemp at runtime -> patched already

import pip._internal.cli.main

sys.exit(pip._internal.cli.main.main())
