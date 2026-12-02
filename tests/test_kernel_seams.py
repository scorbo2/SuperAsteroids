"""The game kernel's test-only seams, counted instead of remembered.

`GameState` keeps a handful of one-line methods that just call the matching
`GameField` verb (`_damage_ufo` -> `field.damage_ufo`). They exist for one
reason: the suite is deliberately white-box, and those names were the surface a
generation of tests was written against. Production code calls the field verb
directly.

That is a comfortable arrangement and it rots on contact. A seam with no
production caller is invisible to every normal review - it looks like API, it
tests green, and it quietly keeps a rule in two places (the seam's signature
and the verb's). Meanwhile the newest of them was deleted the day its subsystem
moved to `states/passes/`, which is the end every one of them should have.

So the set is registered below, and the registry is checked for exact
equality: a NEW seam has to be justified by name, and a seam the suite stops
calling has to be deleted. It only ever shrinks. (`_WorldView` descriptors like
`state._asteroids` are NOT in this registry: they are the sanctioned way for a
test to hand the kernel a field, and they hold no logic to drift.)

Run from the project root with:

    python -m unittest discover -s tests -v
"""

import ast
import pathlib
import re
import unittest

import superasteroids.states.game as game_module
import superasteroids.states.field as field_module

PROJECT_ROOT = pathlib.Path(game_module.__file__).resolve().parents[2]
GAME_PATH = PROJECT_ROOT / "superasteroids" / "states" / "game.py"
PRODUCTION_ROOT = PROJECT_ROOT / "superasteroids"
TESTS_DIR = PROJECT_ROOT / "tests"

GAME_STATE = "GameState"

# Seam -> why it is still here. Retiring one means migrating its test call
# sites to `state._field.<verb>(...)` and deleting the method; nothing else.
# Retired so far: `_detonate_mine`, which went in the same commit as the tests
# that called it, when the mine pass moved to `states/passes/mines.py`. That is
# the pattern every remaining entry should follow.
SEAMS_KEPT_FOR_TESTS = {
    "_apply_asteroid_impact": "4 call sites in test_game_state_drops.py; the "
                              "impact rules moved to GameField in phase 1",
    "_powerup_drop_chance": "1 call site in test_game_state_drops.py",
    "_damage_ufo": "4 call sites in test_game_state_ufos.py",
    "_destroy_ufo": "10 call sites in test_game_state_ufos.py",
    "_destroy_drop": "3 call sites in test_game_state_drops.py",
    "_drops": "property view, 13 call sites across 4 files; a candidate to "
              "become a _WorldView like the object lists",
}


def game_state_class(tree):
    return next(node for node in ast.walk(tree)
                if isinstance(node, ast.ClassDef) and node.name == GAME_STATE)


def forwarded_member(method):
    """The `GameField` member a one-statement method just forwards to.

    Either a verb call (`self._field.damage_ufo(...)`) or a property read
    (`self._field.drops`) - the second kind is how a kernel property ends up as
    a seam. Docstrings are not statements for this purpose: a seam may explain
    itself, which is how most of these lines stay honest.
    """
    body = [statement for statement in method.body
            if not (isinstance(statement, ast.Expr)
                    and isinstance(statement.value, ast.Constant))]
    if len(body) != 1:
        return None
    statement = body[0]
    if not isinstance(statement, (ast.Return, ast.Expr)):
        return None
    forwarded = statement.value
    target = forwarded.func if isinstance(forwarded, ast.Call) else forwarded
    if not isinstance(target, ast.Attribute):
        return None
    owner = target.value
    if (isinstance(owner, ast.Attribute) and owner.attr == "_field"
            and isinstance(owner.value, ast.Name)
            and owner.value.id == "self"):
        return target.attr
    return None


def is_property(method):
    return any(getattr(dec, "id", getattr(dec, "attr", "")) == "property"
               for dec in method.decorator_list)


def kernel_seams():
    """`GameState` methods that are nothing but a forward to the field.

    Name -> (member, is_property). The flag matters because a property is
    reached without parentheses, and a counter that insists on `()` reports a
    live seam as dead.
    """
    tree = ast.parse(GAME_PATH.read_text())
    found = {}
    for node in game_state_class(tree).body:
        if not isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        verb = forwarded_member(node)
        if verb is not None:
            found[node.name] = (verb, is_property(node))
    return found


def call_sites(name, root, is_property):
    """How often `root`'s Python files reach `name` (its definition aside)."""
    reference = re.compile(r"\." + name + (r"\b" if is_property else r"\("))
    hits = 0
    for path in sorted(root.rglob("*.py")):
        for line in path.read_text().split("\n"):
            stripped = line.strip()
            if stripped.startswith(("def " + name, "from ", "import ")):
                continue  # the seam's own definition is not a call
            hits += len(reference.findall(line))
    return hits


class KernelSeamRegistryTests(unittest.TestCase):
    def test_the_kernel_seams_are_exactly_the_registered_ones(self):
        """No new seam without a reason, no old seam left standing.

        A seam added to production is usually a mistake: the pipeline is meant
        to call `self._field.<verb>`, and a forward in the middle of the frame
        order hides which object actually owns the rule.
        """
        found = set(kernel_seams())
        registered = set(SEAMS_KEPT_FOR_TESTS)
        self.assertFalse(
            found - registered,
            f"new test-only seam(s) {sorted(found - registered)}: call "
            f"GameField's verb from production and delete the seam, or "
            f"register it in SEAMS_KEPT_FOR_TESTS with the reason it lives")
        self.assertFalse(
            registered - found,
            f"SEAMS_KEPT_FOR_TESTS still lists {sorted(registered - found)}, "
            f"which no longer exists - strike the entry")

    def test_no_seam_is_reachable_from_production_code(self):
        """The seams are a test surface; the pipeline uses the field directly.

        The day production calls `state._damage_ufo`, the verb has a second
        front door and the seam can no longer be deleted, which is how a
        refactoring brake gets installed one convenience at a time.
        """
        seams = kernel_seams()
        orphans = {name: call_sites(name, PRODUCTION_ROOT, seams[name][1])
                   for name in seams}
        called = {name: hits for name, hits in orphans.items() if hits}
        self.assertFalse(
            called,
            f"seam(s) called from production: {called}; call "
            f"self._field.<verb> there instead so the seam stays deletable")

    def test_every_registered_seam_is_still_called_by_a_test(self):
        """A seam nobody calls is deleted now, not remembered forever.

        This is the half of the ratchet that actually shrinks the kernel: the
        registry is only a debt ledger if entries leave it.
        """
        seams = kernel_seams()
        unused = {name: SEAMS_KEPT_FOR_TESTS[name]
                  for name in SEAMS_KEPT_FOR_TESTS
                  if name in seams
                  and call_sites(name, TESTS_DIR, seams[name][1]) == 0}
        self.assertFalse(
            unused,
            f"seam(s) no test calls any more: {sorted(unused)} - delete the "
            f"method(s) and the registry entries")

    def test_every_seam_forwards_to_a_real_field_member(self):
        """The seam/verb pairing is checked, not assumed.

        A renamed verb would otherwise surface as an AttributeError in
        whichever test happens to poke the seam - months later, in someone
        else's diff.
        """
        for name, (member, _property) in sorted(kernel_seams().items()):
            self.assertTrue(
                hasattr(field_module.GameField, member),
                f"seam {name} forwards to GameField.{member}, which does not "
                f"exist")


if __name__ == "__main__":
    unittest.main()
