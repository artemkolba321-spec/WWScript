import unittest

from src.linter import lint
from src.parser import parse


class WWCLinterTests(unittest.TestCase):
    def test_string_concatenation_is_warning_wwc_001(self):
        source = 'name := "Ada"\nio.print("Hello " + name)'
        diagnostics = lint(parse(source), source)
        self.assertIn("WWC.001", [item.code for item in diagnostics])
        self.assertIn("WARNING", [item.severity for item in diagnostics])

    def test_reference_interpolation_has_no_wwc_001_warning(self):
        source = 'name := "Ada"\nio.print("Hello ^(name)")'
        diagnostics = lint(parse(source), source)
        self.assertNotIn("WWC.001", [item.code for item in diagnostics])

    def test_tabs_and_non_four_space_indentation_warn(self):
        source = 'if true {\n\tio.print("tab")\n  io.print("two spaces")\n}'
        diagnostics = lint(parse(source), source)
        warnings = [item for item in diagnostics if item.code == "WWC.002"]
        self.assertEqual(len(warnings), 2)


if __name__ == "__main__":
    unittest.main()
