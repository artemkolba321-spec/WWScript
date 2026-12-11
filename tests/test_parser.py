import unittest

from src import ast
from src.parser import ParserError, parse


class ParserTests(unittest.TestCase):
    def test_single_import(self):
        declaration = parse("import std.io").body[0]
        self.assertIsInstance(declaration, ast.ImportDeclaration)
        self.assertEqual(declaration.paths, [["std", "io"]])

    def test_grouped_import(self):
        declaration = parse("import std.{io, match}").body[0]
        self.assertEqual(
            declaration.paths,
            [["std", "io"], ["std", "match"]],
        )

    def test_multiple_imports(self):
        declaration = parse("import std.io, std.match").body[0]
        self.assertEqual(
            declaration.paths,
            [["std", "io"], ["std", "match"]],
        )

    def test_variable_and_precedence(self):
        tree = parse("let total = 2 + 3 * 4")
        declaration = tree.body[0]
        self.assertIsInstance(declaration, ast.VariableDeclaration)
        self.assertEqual(declaration.kind, "let")
        self.assertEqual(declaration.name, "total")
        self.assertEqual(declaration.initializer.operator, "+")
        self.assertEqual(declaration.initializer.right.operator, "*")

    def test_variable_with_reference_type_annotation(self):
        declaration = parse('let user: ^str = io.read("name")').body[0]
        self.assertIsInstance(declaration, ast.VariableDeclaration)
        self.assertEqual(declaration.name, "user")
        self.assertEqual(declaration.type_annotation, "^str")
        self.assertIsInstance(declaration.initializer, ast.CallExpression)

    def test_variable_with_plain_type_annotation(self):
        declaration = parse("let count: i32 = 10").body[0]
        self.assertEqual(declaration.type_annotation, "i32")

    def test_array_constructor_call(self):
        call = parse("Array(user)").body[0].expression
        self.assertIsInstance(call, ast.CallExpression)
        self.assertEqual(call.callee.name, "Array")
        self.assertEqual(call.arguments[0].name, "user")

    def test_boolean_and_null_literals(self):
        values = parse("const yes = true\nconst no = false\nconst empty = null").body
        self.assertTrue(values[0].initializer.value)
        self.assertFalse(values[1].initializer.value)
        self.assertIsNone(values[2].initializer.value)

    def test_short_variable_declaration_with_new(self):
        declaration = parse("shop := new Ecom").body[0]
        self.assertIsInstance(declaration, ast.VariableDeclaration)
        self.assertEqual(declaration.kind, "let")
        self.assertEqual(declaration.name, "shop")
        self.assertIsInstance(declaration.initializer, ast.NewExpression)
        self.assertEqual(declaration.initializer.callee.name, "Ecom")

    def test_new_with_constructor_arguments_syntax(self):
        expression = parse("shop := new Ecom(1)").body[0].initializer
        self.assertIsInstance(expression, ast.NewExpression)
        self.assertEqual(expression.arguments[0].value, 1)

    def test_const_and_call(self):
        call = parse("const answer = calculate(40, 2)").body[0].initializer
        self.assertIsInstance(call, ast.CallExpression)
        self.assertEqual(call.arguments[0].value, 40)

    def test_member_call(self):
        call = parse('io.print("hello")').body[0].expression
        self.assertIsInstance(call, ast.CallExpression)
        self.assertIsInstance(call.callee, ast.MemberExpression)
        self.assertEqual(call.callee.property, "print")

    def test_keyword_as_member_name(self):
        call = parse("match.taimstamptz()").body[0].expression
        self.assertIsInstance(call, ast.CallExpression)
        self.assertIsInstance(call.callee, ast.MemberExpression)
        self.assertEqual(call.callee.object.name, "match")
        self.assertEqual(call.callee.property, "taimstamptz")

    def test_function(self):
        function = parse("fn greet(name) { io.print(name) }").body[0]
        self.assertIsInstance(function, ast.FunctionDeclaration)
        self.assertEqual(function.parameters, ["name"])
        self.assertIsInstance(function.body.body[0], ast.ExpressionStatement)

    def test_if_elif_else(self):
        statement = parse(
            "if x > 1 { foo() } elif x == 1 { bar() } else { baz() }"
        ).body[0]
        self.assertIsInstance(statement, ast.IfStatement)
        self.assertEqual(len(statement.elif_branches), 1)
        self.assertIsNotNone(statement.alternate)


    def test_object_literal(self):
        obj = parse('const user = { id: 1, name: "bob" }').body[0].initializer
        self.assertIsInstance(obj, ast.ObjectLiteral)
        self.assertEqual([name for name, _ in obj.fields], ["id", "name"])
        self.assertEqual(obj.fields[0][1].value, 1)

    def test_object_fields_without_commas(self):
        obj = parse('const user = { id: 1\n name: "bob" }').body[0].initializer
        self.assertIsInstance(obj, ast.ObjectLiteral)
        self.assertEqual(len(obj.fields), 2)

    def test_collection_of_objects(self):
        source = """
const users = {
    { id: 1, name: "bob" },
    { id: 2, name: "alex" }
}
"""
        collection = parse(source).body[0].initializer
        self.assertIsInstance(collection, ast.CollectionLiteral)
        self.assertEqual(len(collection.elements), 2)
        self.assertIsInstance(collection.elements[0], ast.ObjectLiteral)

    def test_collection_without_element_commas(self):
        collection = parse('const users = { { id: 1 }\n { id: 2 } }').body[0].initializer
        self.assertIsInstance(collection, ast.CollectionLiteral)
        self.assertEqual(len(collection.elements), 2)


    def test_module_declaration(self):
        module = parse("""
mod math {
    fn round(number) {
        number
    }
}
""").body[0]
        self.assertIsInstance(module, ast.ModuleDeclaration)
        self.assertEqual(module.name, "math")
        self.assertIsInstance(module.body, ast.BlockStatement)
        self.assertEqual(module.body.body[0].name, "round")

    def test_module_with_multiple_functions(self):
        module = parse("""
mod math {
    fn ceil(number) { number }
    fn floor(number) { number }
}
""").body[0]
        self.assertEqual(
            [item.name for item in module.body.body],
            ["ceil", "floor"],
        )


    def test_class_declaration(self):
        declaration = parse("""
class Ecom {
    fn getUserData() {
        io.print("users")
    }
}
""").body[0]
        self.assertIsInstance(declaration, ast.ClassDeclaration)
        self.assertEqual(declaration.name, "Ecom")
        self.assertIsInstance(declaration.body, ast.BlockStatement)
        self.assertIsInstance(
            declaration.body.body[0],
            ast.FunctionDeclaration,
        )
        self.assertEqual(declaration.body.body[0].name, "getUserData")

    def test_empty_arrow_function_callback(self):
        callback = parse("items.foreach(() => { io.print(1) })").body[0].expression.arguments[0]
        self.assertIsInstance(callback, ast.ArrowFunctionExpression)
        self.assertEqual(callback.parameters, [])
        self.assertIsInstance(callback.body, ast.BlockStatement)

    def test_arrow_function_with_parameter(self):
        callback = parse("items.foreach((item) => { io.print(item) })").body[0].expression.arguments[0]
        self.assertIsInstance(callback, ast.ArrowFunctionExpression)
        self.assertEqual(callback.parameters, ["item"])

    def test_lambda_single_parameter_expression(self):
        expression = parse("square := lambda x => x * x").body[0].initializer
        self.assertIsInstance(expression, ast.LambdaFunctionExpression)
        self.assertEqual(expression.parameters, ["x"])
        self.assertIsInstance(expression.body, ast.BinaryExpression)

    def test_lambda_multiple_parameters_and_block(self):
        expression = parse("combine := lambda (a, b) => { result := a + b\n result }").body[0].initializer
        self.assertIsInstance(expression, ast.LambdaFunctionExpression)
        self.assertEqual(expression.parameters, ["a", "b"])
        self.assertIsInstance(expression.body, ast.BlockStatement)

    def test_ternary_expression(self):
        expression = parse("result := ready ? 1 : 2").body[0].initializer
        self.assertIsInstance(expression, ast.ConditionalExpression)
        self.assertEqual(expression.test.name, "ready")

    def test_multiline_ternary_expression(self):
        expression = parse("result := ready\n    ? firstValue\n    : secondValue").body[0].initializer
        self.assertIsInstance(expression, ast.ConditionalExpression)
        self.assertEqual(expression.consequent.name, "firstValue")
        self.assertEqual(expression.alternate.name, "secondValue")

    def test_return_statement(self):
        statement = parse("fn answer() { return 42 }").body[0].body.body[0]
        self.assertIsInstance(statement, ast.ReturnStatement)
        self.assertEqual(statement.value.value, 42)

    def test_unexpected_token(self):
        with self.assertRaises(ParserError):
            parse("let = 3")

    def test_adjacent_expressions_on_same_line_are_syntax_error(self):
        with self.assertRaisesRegex(ParserError, "Unexpected token"):
            parse("let value = 1 unexpected token")

    def test_oop_class_members_and_legacy_inheritance(self):
        tree = parse("""
class Dog legacy Animal {
    public name: ^str = "Buddy"
    private age: i8 = 3
    public fn speak() { this.name }
}
""")
        declaration = tree.body[0]
        self.assertEqual(declaration.parent_name, "Animal")
        self.assertFalse(declaration.is_abstract)
        self.assertIsInstance(declaration.body.body[0], ast.ClassField)
        self.assertEqual(declaration.body.body[0].visibility, "public")
        self.assertEqual(declaration.body.body[1].visibility, "private")
        self.assertIsInstance(declaration.body.body[2], ast.FunctionDeclaration)

    def test_abstract_class_and_method(self):
        declaration = parse("""
abstract class Shape {
    abstract fn area()
}
""").body[0]
        self.assertTrue(declaration.is_abstract)
        self.assertTrue(declaration.body.body[0].is_abstract)
        self.assertIsNone(declaration.body.body[0].body)

    def test_this_member_assignment(self):
        assignment = parse("this.name = value").body[0].expression
        self.assertIsInstance(assignment, ast.AssignmentExpression)
        self.assertIsInstance(assignment.target, ast.MemberExpression)


if __name__ == "__main__":
    unittest.main()
