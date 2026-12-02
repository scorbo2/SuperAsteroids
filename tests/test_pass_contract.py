"""The contract of `superasteroids.states.passes`, enforced not promised.

`states/passes/__init__.py` spells the rules out: a pass is a plain function of
the world, the frame order is the only thing allowed to call one, and every
change a pass makes goes through a `GameField` verb. Prose is not enforcement,
and every one of those rules is the kind that gets quietly broken by a
well-intentioned refactor - one `from superasteroids.states.game import ...`
inside a collision pass and the frame order silently splits across two files,
where only a player would notice.

So this file reads the package's source instead of playing the game. It is the
same shape as `test_constants.py`, which audits the constants facade for the
same class of invisible failure, and it costs milliseconds.

Two layers of detection, in a deliberate order. A module-level import of the
kernel from a pass is the loudest failure available: the kernel imports the
passes, so the entire suite dies in `conftest` on a circular-import error. The
AST checks are here for the couplings that would crash nothing - an import
tucked into a function body, a `TYPE_CHECKING` block, a bare `GameState` named
in a helper. Nine deliberate violations, nine red runs.

Run from the project root with:

    python -m unittest discover -s tests -v
"""

import ast
import importlib
import importlib.util
import inspect
import pathlib
import pkgutil
import typing
import unittest

import superasteroids.states.passes as passes_package

PASS_PACKAGE = "superasteroids.states.passes"
KERNEL = "superasteroids.states.game"

# Who is allowed to import a pass: the frame order, which lives in the game
# kernel today. If the kernel ever becomes a package, this set grows - and the
# argument for the change had better be as good as the rule it trades away.
PASS_CONSUMERS = frozenset({"superasteroids.states.game"})

# A pass answers with a verdict. `None` means "this pass cannot end the game",
# so the frame order may ignore its result; `bool` means False has just asked
# for Game Over and the rest of the frame must not run. `Optional[bool]` is the
# second claim spelled a looser way and counts as it.
VERDICTS = (None, bool, typing.Optional[bool])

PASSES_DIR = pathlib.Path(passes_package.__file__).resolve().parent
# <root>/superasteroids/states/passes, three levels below the root.
PROJECT_ROOT = PASSES_DIR.parents[2]


def pass_names():
    """Submodule names of the passes package (`__init__` excluded)."""
    found = pkgutil.iter_modules(passes_package.__path__)
    return sorted(module.name for module in found)


def package_files():
    """Every module of the package, `__init__` included, name -> path."""
    return {path.stem: path for path in sorted(PASSES_DIR.glob("*.py"))}


def module_of(path):
    """Dotted module name for a file under the project root."""
    parts = list(path.relative_to(PROJECT_ROOT).parts)
    if parts[-1] == "__init__.py":
        parts.pop()
    elif parts[-1].endswith(".py"):
        parts[-1] = parts[-1][:-len(".py")]
    return ".".join(parts)


def absolute_imports(tree, package):
    """Absolute dotted names a module imports, relative forms folded in.

    `package` is the CONTAINING package, which is what lets `from .. import
    game` collapse into the same string as the absolute import it means: this
    file audits coupling, not spelling.
    """
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
            continue
        if not isinstance(node, ast.ImportFrom):
            continue
        dots = "." * node.level
        prefix = f"{node.module}." if node.module else ""
        for alias in node.names:
            relative = f"{dots}{prefix}{alias.name}"
            found.add(importlib.util.resolve_name(relative, package)
                      if node.level else f"{node.module}.{alias.name}")
        if node.module:
            found.add(importlib.util.resolve_name(f"{dots}{node.module}",
                                                  package)
                      if node.level else node.module)
    return found


def kernel_contacts(path):
    """Ways this module of the package would couple itself to the kernel."""
    tree = ast.parse(path.read_text())
    contacts = [f"imports {dotted}"
                for dotted in sorted(absolute_imports(tree, PASS_PACKAGE))
                if dotted == KERNEL or dotted.startswith(KERNEL + ".")]
    contacts += ["names GameState"
                 for node in ast.walk(tree)
                 if isinstance(node, ast.Name) and node.id == "GameState"]
    contacts += ["reaches GameState"
                 for node in ast.walk(tree)
                 if isinstance(node, ast.Attribute)
                 and node.attr == "GameState"]
    return contacts


def app_lines(path):
    """Lines where a pass reaches `field.app` instead of a kernel verb.

    A pass may ask the world to make a noise or end the run (`field.play`,
    `field.game_over`). Walking around the field to the app itself would let it
    pause the game, resize the window, or swap the state stack.
    """
    return sorted(node.lineno
                  for node in ast.walk(ast.parse(path.read_text()))
                  if isinstance(node, ast.Attribute) and node.attr == "app")


def passes_of(module):
    """Public functions DEFINED in a pass module, sorted by name.

    Read off the live module, because its signature and annotations ARE the
    contract. Imports are excluded: a module may re-export what it likes.
    """
    return [value for name, value in sorted(vars(module).items())
            if not name.startswith("_")
            and inspect.isfunction(value)
            and value.__module__ == module.__name__]


def pass_importers():
    """Production modules that import the passes package."""
    importers = set()
    for path in sorted(PROJECT_ROOT.rglob("superasteroids/**/*.py")):
        if PASSES_DIR in path.parents:
            continue  # the package auditing itself is not a consumer
        name = module_of(path)
        if any(dotted == PASS_PACKAGE or dotted.startswith(PASS_PACKAGE + ".")
               for dotted in absolute_imports(ast.parse(path.read_text()),
                                              name.rsplit(".", 1)[0])):
            importers.add(name)
    return importers


class PassSignatureTests(unittest.TestCase):
    def test_every_pass_module_declares_at_least_one_pass(self):
        """A pass module with no public pass is dead weight or a mistake.

        Either a subsystem moved in and nothing was made callable, or the
        module became a junk drawer - and the frame order cannot be calling it
        either way.
        """
        for name in pass_names():
            module = importlib.import_module(f"{PASS_PACKAGE}.{name}")
            self.assertTrue(passes_of(module),
                            f"states/passes/{name}.py declares no public pass")

    def test_every_pass_takes_the_field_then_the_live_screen_size(self):
        """Exactly `(field, width, height)`: positional, and never defaulted.

        The argument list IS the seam. A pass that could see the game state, or
        that could be handed a stale window size, or that grew a fourth
        parameter for one convenient caller, has stopped being one line of the
        frame order.
        """
        for name in pass_names():
            module = importlib.import_module(f"{PASS_PACKAGE}.{name}")
            for func in passes_of(module):
                parameters = list(inspect.signature(func).parameters.values())
                self.assertEqual(
                    [p.name for p in parameters],
                    ["field", "width", "height"],
                    f"{name}.{func.__name__} must be (field, width, height)")
                self.assertTrue(
                    all(p.kind is inspect.Parameter.POSITIONAL_OR_KEYWORD
                        for p in parameters),
                    f"{name}.{func.__name__} must take plain positional "
                    f"arguments, not keyword-only or *args")
                self.assertTrue(
                    all(p.default is inspect.Parameter.empty
                        for p in parameters),
                    f"{name}.{func.__name__} must not default the screen "
                    f"size: every wrap check needs the LIVE window")

    def test_every_pass_declares_its_verdict(self):
        """The return annotation is `bool` or `None`, and never missing."""
        for name in pass_names():
            module = importlib.import_module(f"{PASS_PACKAGE}.{name}")
            for func in passes_of(module):
                verdict = inspect.signature(func).return_annotation
                self.assertIsNot(
                    verdict, inspect.Parameter.empty,
                    f"{name}.{func.__name__} must annotate its verdict, or "
                    f"its caller cannot know if the frame may continue")
                self.assertIn(
                    verdict, VERDICTS,
                    f"{name}.{func.__name__} annotates {verdict!r}; a pass "
                    f"answers bool or None")


class PassIsolationTests(unittest.TestCase):
    def test_no_pass_module_couples_to_the_game_kernel(self):
        """Nothing in `states/passes/` may import or name `GameState`.

        The frame order IS the gameplay specification: which pass runs first
        decides who survives. A pass holding the state could reorder it, and
        the two halves of that order would then live in different files.

        The scan is textual on purpose. The forbidden thing is the dependency,
        and one smuggled in below module level is no less a dependency for
        being invisible to an import of the package.
        """
        for name, path in package_files().items():
            contacts = kernel_contacts(path)
            self.assertFalse(
                contacts,
                f"states/passes/{name}.py couples to the kernel: {contacts}")

    def test_no_pass_module_reaches_past_the_field_for_the_app(self):
        """`.app` is the kernel's business: cues and Game Over are verbs."""
        for name, path in package_files().items():
            lines = app_lines(path)
            self.assertFalse(
                lines,
                f"states/passes/{name}.py touches `.app` at line(s) {lines}; "
                f"use field.play(...) or field.game_over(...) instead")

    def test_only_the_frame_order_imports_the_passes(self):
        """Passes are called from one place, in the declared order.

        If a weapon, a HUD widget, or a debug helper starts calling a pass, the
        frame has two orders and the collision rules are a rumour. Tests may
        call passes directly - that is how they stay unit tests - production
        code may not.
        """
        self.assertEqual(
            pass_importers(), set(PASS_CONSUMERS),
            "only the frame order may import a pass: the frame is the loop in "
            "the kernel's update(), and it has to stay that single loop")


if __name__ == "__main__":
    unittest.main()
