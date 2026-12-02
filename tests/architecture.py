"""Shared plumbing for the architecture guards (see tests/README.md).

`test_pass_contract.py` and `test_kernel_seams.py` both answer structural
questions - "does this class still have that method", "what does this module
import" - by reading the source with `ast` instead of by playing the game. The
reading is identical; only the questions differ. This module holds the reading
so the two guards cannot drift into locating `GameState` in subtly different
ways, and so a third guard can start from its question rather than from a
parser.

Two rules for anyone adding to this file:

  * It stays test-only. Nothing under `superasteroids/` may import it, and a
    guard is its only kind of caller.
  * It reports STRUCTURE and never judgement. No rule belongs here: a rule in a
    helper is enforced only by whichever test happened to pass the right
    arguments, which is precisely the arrangement these guards replaced.

Like the rest of `tests/`, this is a module pytest does not collect (no `test_`
prefix) and the guards import by name, the same way they import
`weapon_setup`.

Run the guards from the project root with:

    python -m pytest tests/test_pass_contract.py tests/test_kernel_seams.py -q
"""

import ast
import pathlib

import superasteroids

# The repo root: the directory that has `superasteroids/` and `tests/` in it.
PROJECT_ROOT = pathlib.Path(superasteroids.__file__).resolve().parents[1]
PRODUCTION_ROOT = PROJECT_ROOT / "superasteroids"
TESTS_DIR = PROJECT_ROOT / "tests"

KERNEL_PATH = PRODUCTION_ROOT / "states" / "game.py"


def module_path(module) -> pathlib.Path:
    """The source file a loaded module was imported from."""
    return pathlib.Path(module.__file__).resolve()


def tree_of(path: pathlib.Path) -> ast.Module:
    """The parsed source of a file, fresh off disk (never a cached import).

    Guards must read what a reviewer would read: a stale `.pyc` or a module
    object another test monkeypatched tells you about a different program.
    """
    return ast.parse(path.read_text())


def module_tree(module) -> ast.Module:
    """The parsed source of a loaded module."""
    return tree_of(module_path(module))


def class_def(tree: ast.Module, name: str):
    """The top-level or nested class named `name`, or a raised LookupError.

    Raising (rather than returning None) is the friendlier failure: the guard
    that asked for the class is the one that can explain why it matters.
    """
    for node in ast.walk(tree):
        if isinstance(node, ast.ClassDef) and node.name == name:
            return node
    raise LookupError(f"no class named {name!r} in this module")


def method_def(class_node: ast.ClassDef, name: str):
    """A direct method of `class_node` named `name` (not an inherited one)."""
    for node in class_node.body:
        if (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == name):
            return node
    raise LookupError(f"class {class_node.name} has no method {name!r}")


def dotted_name(path: pathlib.Path) -> str:
    """The dotted module name a file under the project root would import as."""
    parts = list(path.relative_to(PROJECT_ROOT).parts)
    if parts[-1] == "__init__.py":
        parts.pop()
    elif parts[-1].endswith(".py"):
        parts[-1] = parts[-1][:-len(".py")]
    return ".".join(parts)
