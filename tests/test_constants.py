"""Invariants of the superasteroids.constants package.

game_constants.py was one 631-line module; it is now ~14 domain modules behind a
re-exporting facade. That shape has a few failure modes that are invisible to
the rest of the suite, so they get pinned here:

  * two modules defining the same name - the facade's import order would
    silently pick one and the other value would be dead;
  * __all__ drifting from what the modules actually define;
  * an import cycle between constant modules (only avoidable by keeping the
    dependency graph a DAG, which is easy to break while "just moving" values).

Run from the project root with:

    python -m unittest discover -s tests -v
"""

import ast
import importlib
import pathlib
import unittest

import superasteroids.constants as facade

CONSTANTS_DIR = pathlib.Path(facade.__file__).resolve().parent


def defined_names(module_name):
    """UPPER_CASE names assigned at this module's top level.

    Read from the AST, not the module dict: the dict also contains everything
    the module imports, which would make every cross-module import look like a
    duplicate definition.
    """
    path = CONSTANTS_DIR / f"{module_name}.py"
    tree = ast.parse(path.read_text())
    names = set()
    for node in tree.body:
        if isinstance(node, ast.Assign):
            names.update(t.id for t in node.targets if isinstance(t, ast.Name))
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
    return {n for n in names if n.isupper()}


def module_names():
    return sorted(p.stem for p in CONSTANTS_DIR.glob("*.py") if p.stem != "__init__")


def import_edges():
    """module -> set of constant modules it imports from."""
    edges = {}
    for mod in module_names():
        tree = ast.parse((CONSTANTS_DIR / f"{mod}.py").read_text())
        deps = set()
        for node in ast.walk(tree):
            if (isinstance(node, ast.ImportFrom) and node.module
                    and node.module.startswith("superasteroids.constants.")):
                deps.add(node.module.rsplit(".", 1)[-1])
        edges[mod] = deps
    return edges


class ConstantsPackageTests(unittest.TestCase):
    def test_no_name_is_defined_twice(self):
        """A duplicate would be shadowed by the facade, hiding one value."""
        owners = {}
        for mod in module_names():
            for name in defined_names(mod):
                owners.setdefault(name, []).append(mod)
        dupes = {n: mods for n, mods in owners.items() if len(mods) > 1}
        self.assertFalse(dupes, f"constant(s) defined in more than one module: {dupes}")

    def test_all_matches_the_modules(self):
        """__all__ is exactly the union of what the modules define."""
        actual = set()
        for mod in module_names():
            actual |= defined_names(mod)
        declared = set(facade.__all__)
        self.assertFalse(actual - declared,
                         f"defined but not exported in __all__: {sorted(actual - declared)}")
        self.assertFalse(declared - actual,
                         f"in __all__ but defined nowhere: {sorted(declared - actual)}")

    def test_all_is_sorted_and_unique(self):
        self.assertEqual(list(facade.__all__), sorted(set(facade.__all__)),
                         "__all__ must be sorted and free of duplicates")

    def test_every_exported_name_resolves(self):
        missing = [n for n in facade.__all__ if not hasattr(facade, n)]
        self.assertFalse(missing, f"__all__ names that do not resolve: {missing}")

    def test_constants_have_no_import_cycles(self):
        edges = import_edges()

        def reachable(node, seen):
            for dep in edges.get(node, ()):
                if dep in seen or reachable(dep, seen | {dep}):
                    return True
            return False

        cyclic = [m for m in edges if reachable(m, {m})]
        self.assertFalse(cyclic, f"import cycle between constant modules: {cyclic}")

    def test_facade_matches_direct_module_imports(self):
        """The facade must hand out the same object a direct import would."""
        for mod in module_names():
            module = importlib.import_module(f"superasteroids.constants.{mod}")
            for name in defined_names(mod):
                self.assertIs(getattr(facade, name), getattr(module, name),
                              f"{name} differs between facade and {mod}.py")


if __name__ == "__main__":
    unittest.main()
