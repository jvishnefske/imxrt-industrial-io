"""Checks for the values the tools take from their command line.

The tools under tools/, design/ and imx6/minimal/tools/ hand file names from argv to open(), pcbnew and child
processes, and many runs are assembled by an agent rather than typed by a person. A slip in such a command line must
not be able to read or overwrite an arbitrary file. Every such value goes through this module first, and only the
checked result is used after that:

- checked_path resolves a name (symlinks followed) and refuses it unless it lies in an allowed root: this checkout or
  one beside it, the working directory, the temporary directory, the read-only Nix store, or a directory listed in
  $IMXRT_PATH_ROOTS (separated by os.pathsep; the pipeline scripts add their $WORK directory to it);
- checked_names refuses a comma-separated list of net names that a child process would read as an option;
- checked_seconds turns a time limit into plain digits for a child process, to the millisecond.

A refusal is a SystemExit that names the value, raised before anything is read, written or run.
"""

import os
import string
import tempfile

CHECKOUT = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
ROOTS_ENV = "IMXRT_PATH_ROOTS"
NAME_STARTS = (*string.ascii_letters, *string.digits, "+", "/", "_")


def allowed_roots():
    """The resolved directories a command-line path may live in; never the filesystem root itself."""
    tmp = tempfile.gettempdir()
    roots = [CHECKOUT, os.path.dirname(CHECKOUT), os.getcwd(), tmp, "/nix/store"]
    if os.path.basename(tmp).startswith("nix-shell."):  # `nix develop` puts TMPDIR in a directory of its own
        roots.append(os.path.dirname(tmp))
    roots += os.environ.get(ROOTS_ENV, "").split(os.pathsep)
    return [r for r in (os.path.realpath(x) for x in roots if x) if r != os.path.sep]


def checked_path(value):
    """The resolved absolute form of the path `value`, which must lie in an allowed root."""
    path = os.path.realpath(os.fspath(value))
    roots = tuple(allowed_roots())
    refusal = f"{path}: outside the allowed directories; add its directory to ${ROOTS_ENV} to allow it"
    if not path.startswith(roots):
        raise SystemExit(refusal)
    # the prefix test alone would accept /src/board-old for the root /src/board
    if not any(path == r or path.startswith(r + os.path.sep) for r in roots):
        raise SystemExit(refusal)
    return path


def checked_names(text):
    """`text`, a comma-separated list of names (possibly empty) to pass on to a child process."""
    if not text:
        return ""
    if not text.startswith(NAME_STARTS):
        raise SystemExit(f"{text!r}: expected a comma-separated list of names")
    return text


def checked_seconds(value):
    """The time limit `value`, a positive number of seconds, as the text to pass on to a child process."""
    try:
        milliseconds = int(float(value) * 1000)
    except (OverflowError, ValueError):  # inf, nan or no number at all
        milliseconds = 0
    if milliseconds <= 0:
        raise SystemExit(f"{value!r}: expected a positive number of seconds")
    return str(milliseconds / 1000)
