import unittest

from src.parser import parse
from src.runtime import Interpreter, WWSRuntimeError


class RuntimeTests(unittest.TestCase):
    def run_source(self, source, inputs=None):
        output = []
        values = iter(inputs or [])
        interpreter = Interpreter(
            input_function=lambda prompt="": next(values),
            output_function=output.append,
        )
        result = interpreter.interpret(parse(source))
        return result, output

    def test_arithmetic_and_variables(self):
        _, output = self.run_source('let total = 2 + 3 * 4\nio.print(total)')
        self.assertEqual(output, ["14"])

    def test_const_cannot_be_reassigned(self):
        interpreter = Interpreter()
        interpreter.interpret(parse("const value = 1"))
        with self.assertRaises(WWSRuntimeError):
            interpreter.globals.assign("value", 2)

    def test_function_call(self):
        _, output = self.run_source(
            "fn greet(name) { io.print(name) }\ngreet(\"WWScript\")"
        )
        self.assertEqual(output, ["WWScript"])

    def test_if_else(self):
        _, output = self.run_source(
            'let number = 3\nif number > 2 { io.print("yes") } '
            'else { io.print("no") }'
        )
        self.assertEqual(output, ["yes"])

    def test_array_foreach(self):
        _, output = self.run_source(
            'const values = {1, 2, 3}\n'
            'values.foreach((item) => { io.print(item) })'
        )
        self.assertEqual(output, ["1", "2", "3"])

    def test_array_add_and_constructor(self):
        _, output = self.run_source(
            'let values = Array(1)\nvalues.add(2)\nio.print(values)'
        )
        self.assertEqual(output, ["[1, 2]"])

    def test_new_class_instantiation_and_method_call(self):
        _, output = self.run_source(
            'class Ecom { fn getUserData() { io.print("users") } }\n'
            'shop := new Ecom\nshop.getUserData()'
        )
        self.assertEqual(output, ["users"])

    def test_class_instantiation(self):
        _, output = self.run_source(
            'class Greeter { fn greet() { io.print("hello") } }\n'
            'let instance = Greeter()\ninstance.greet()'
        )
        self.assertEqual(output, ["hello"])

    def test_math_module_functions(self):
        _, output = self.run_source(
            'import std.math\\n'
            'io.print(math.round(2.6))\\n'
            'io.print(math.ceil(2.1))\\n'
            'io.print(math.floor(2.9))\\n'
            'io.print(math.taimstamptz())'
        )
        self.assertEqual(output[:3], ["3", "3", "2"])
        self.assertTrue(output[3].endswith("+00:00"))

    def test_string_interpolation(self):
        _, output = self.run_source(
            'let username = "Ada"\nio.print("Hello ^(username)")'
        )
        self.assertEqual(output, ["Hello Ada"])

    def test_except_without_error_parameter(self):
        _, output = self.run_source(
            'const values = {1}\n'
            'values.foreach(() => { io.print("ok") })'
            '.except(() => { io.print("handled") })'
        )
        self.assertEqual(output, ["ok"])

    def test_unknown_name_is_wws_runtime_error(self):
        with self.assertRaises(WWSRuntimeError):
            Interpreter().interpret(parse("missingName"))


if __name__ == "__main__":
    unittest.main()
