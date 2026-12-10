import unittest

from src.lexer import LexerError, tokenize


class LexerTests(unittest.TestCase):
    def test_keywords_are_recognized_exactly(self):
        source = "import class fn const let mod for case match new if elif else Array async await"
        tokens = tokenize(source)
        self.assertEqual([t.kind for t in tokens[:-1]], ["KEYWORD"] * 16)

    def test_identifiers_and_keyword_prefixes(self):
        tokens = tokenize("if ifElse ArrayList my_mod")
        self.assertEqual([(t.kind, t.value) for t in tokens[:-1]], [
            ("KEYWORD", "if"),
            ("IDENTIFIER", "ifElse"),
            ("IDENTIFIER", "ArrayList"),
            ("IDENTIFIER", "my_mod"),
        ])

    def test_numbers_and_underscores(self):
        tokens = tokenize("42 12_000 3.14")
        self.assertEqual([t.value for t in tokens[:-1]], ["42", "12_000", "3.14"])

    def test_strings_and_escapes(self):
        tokens = tokenize('"hello\\nworld"')
        self.assertEqual(tokens[0].kind, "STRING")
        self.assertEqual(tokens[0].value, "hello\nworld")

    def test_operators_are_longest_match(self):
        tokens = tokenize("=> == != <= >= := && || ^")
        self.assertEqual([t.value for t in tokens[:-1]],
                         ["=>", "==", "!=", "<=", ">=", ":=", "&&", "||", "^"])

    def test_comments_are_ignored_and_positions_track_lines(self):
        tokens = tokenize("// comment\nlet value = 7")
        self.assertEqual(tokens[0].value, "let")
        self.assertEqual((tokens[0].line, tokens[0].column), (2, 1))

    def test_unexpected_character(self):
        with self.assertRaises(LexerError):
            tokenize("let x = @")

    def test_unterminated_string(self):
        with self.assertRaises(LexerError):
            tokenize('"unfinished')


if __name__ == "__main__":
    unittest.main()
