import unittest

from src import ast
from src.parser import ParserError, parse


class ParserTests(unittest.TestCase):
    def test_grouped_import(self):
        tree = parse("import std.{io, match}")
        declaration = tree.body[0]
        self.assertIsInstance(declaration, ast.ImportDeclaration)
        self.assertEqual(declaration.module, "std")
        self.assertEqual(declaration.names, ["io", "match"])

    def test_empty_import_list_is_rejected(self):
        with self.assertRaises(ParserError):
            parse("import std.{}")

    def test_variable_and_precedence(self):
        tree = parse("let total = 2 + 3 * 4")
        declaration = tree.body[0]
        self.assertIsInstance(declaration, ast.VariableDeclaration)
        self.assertEqual(declaration.kind, "let")
        self.assertEqual(declaration.name, "total")
        self.assertEqual(declaration.initializer.operator, "+")
        self.assertEqual(declaration.initializer.right.operator, "*")

    def test_const_and_call(self):
        tree = parse('const answer = calculate(40, 2)')
        call = tree.body[0].initializer
        self.assertIsInstance(call, ast.CallExpression)
        self.assertEqual(call.arguments[0].value, 40)

    def test_member_call(self):
        tree = parse('io.print("hello")')
        call = tree.body[0].expression
        self.assertIsInstance(call, ast.CallExpression)
        self.assertIsInstance(call.callee, ast.MemberExpression)
        self.assertEqual(call.callee.property, "print")

    def test_function(self):
        tree = parse("fn greet(name) { io.print(name) }")
        function = tree.body[0]
        self.assertIsInstance(function, ast.FunctionDeclaration)
        self.assertEqual(function.parameters, ["name"])
        self.assertIsInstance(function.body.body[0], ast.ExpressionStatement)

    def test_if_elif_else(self):
        tree = parse("if x > 1 { foo() } elif x == 1 { bar() } else { baz() }")
        statement = tree.body[0]
        self.assertIsInstance(statement, ast.IfStatement)
        self.assertEqual(len(statement.elif_branches), 1)
        self.assertIsNotNone(statement.alternate)

    def test_unexpected_token(self):
        with self.assertRaises(ParserError):
            parse("let = 3")


if __name__ == "__main__":
    unittest.main()
