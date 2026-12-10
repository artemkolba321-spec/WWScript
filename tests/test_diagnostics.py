import unittest

from src.diagnostics import (
    classify_exception,
    find_solution,
    format_diagnostic,
    web_search_url,
)


class DiagnosticTests(unittest.TestCase):
    def test_exception_categories(self):
        self.assertEqual(classify_exception(EOFError()), "EOF Error")
        self.assertEqual(classify_exception(KeyboardInterrupt()), "Keyboard Error")
        self.assertEqual(classify_exception(ModuleNotFoundError()), "Import Error")
        self.assertEqual(classify_exception(OSError()), "Input Error")
        self.assertEqual(classify_exception(RuntimeError()), "Runtime Error")
        self.assertEqual(classify_exception(type("BackendError", (Exception,), {})()), "Backend Error")

    def test_offline_search_finds_undefined_name_guide(self):
        guide = find_solution("Undefined name 'user'", "Runtime Error")
        self.assertEqual(guide.code, "WWS-RUN-001")
        self.assertIn("github.com", guide.reference_url)

    def test_report_contains_fix_and_reference_without_network(self):
        report = format_diagnostic(
            ModuleNotFoundError("missing_module"),
            filename="main.wws",
            line=8,
            column=3,
        )
        self.assertIn("[Import Error]", report)
        self.assertIn("main.wws:8:3", report)
        self.assertIn("Suggested fix:", report)
        self.assertIn("https://", report)

    def test_backend_error_has_its_own_offline_guide(self):
        guide = find_solution("internal interpreter failure", "Backend Error")
        self.assertEqual(guide.code, "WWS-BACK-001")
        self.assertIn("interpreter", guide.cause.casefold())
        self.assertIn("#backend-errors", guide.reference_url)

    def test_search_url_can_be_opened_later(self):
        self.assertIn("google.com/search", web_search_url("Undefined name"))


if __name__ == "__main__":
    unittest.main()
