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

    def test_return_value_from_function(self):
        _, output = self.run_source(
            "fn answer() { return 42\\n io.print(99) }\\nio.print(answer())"
        )
        self.assertEqual(output, ["42"])

    def test_return_value_from_method(self):
        _, output = self.run_source(
            "class Calculator { fn answer() { return 42 } }\\n"
            "calculator := new Calculator()\\nio.print(calculator.answer())"
        )
        self.assertEqual(output, ["42"])

    def test_if_else(self):
        _, output = self.run_source(
            'let number = 3\nif number > 2 { io.print("yes") } '
            'else { io.print("no") }'
        )
        self.assertEqual(output, ["yes"])

    def test_lambda_expression_and_call(self):
        _, output = self.run_source("square := lambda x => x * x\nio.print(square(5))")
        self.assertEqual(output, ["25"])

    def test_lambda_multiple_parameters(self):
        _, output = self.run_source("add := lambda (a, b) => a + b\nio.print(add(3, 4))")
        self.assertEqual(output, ["7"])

    def test_lambda_block_body(self):
        _, output = self.run_source("double := lambda (x) => { result := x * 2\n result }\nio.print(double(6))")
        self.assertEqual(output, ["12"])

    def test_ternary_evaluates_only_selected_branch(self):
        _, output = self.run_source('value := 10 > 5 ? "yes" : missingName\nio.print(value)')
        self.assertEqual(output, ["yes"])

    def test_multiline_ternary_runtime(self):
        _, output = self.run_source('value := false\n    ? "yes"\n    : "no"\nio.print(value)')
        self.assertEqual(output, ["no"])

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
            "import std.math\n"
            "io.print(math.round(2.6))\n"
            "io.print(math.ceil(2.1))\n"
            "io.print(math.floor(2.9))\n"
            "io.print(math.taimstamptz())"
        )
        self.assertEqual(output[:3], ["3", "3", "2"])
        self.assertTrue(output[3].endswith("+00:00"))

    def test_string_interpolation(self):
        _, output = self.run_source(
            'let username = "Ada"\nio.print("Hello ^(username)")'
        )
        self.assertEqual(output, ["Hello Ada"])

    def test_regex_extension_module(self):
        _, output = self.run_source(
            'import std.ext.rexexp\n'
            'io.print(rexexp.match("^WW", "WWScript"))\n'
            'io.print(rexexp.replace("[0-9]+", "X", "ID-123"))\n'
            'io.print(rexexp.findall("[A-Z]+", "WW SQL"))'
        )
        self.assertEqual(output, ["true", "ID-X", "[WW, SQL]"])

    def test_standalone_sqlite_module(self):
        _, output = self.run_source(
            'import sqlite3\n'
            'db := sqlite3.connect(":memory:")\n'
            'db.execute("CREATE TABLE users (id INTEGER, name TEXT)")\n'
            'db.execute("INSERT INTO users VALUES (?, ?)", {1, "Ada"})\n'
            'user := db.execute("SELECT id, name FROM users").fetchone()\n'
            'io.print(user.id)\n'
            'io.print(user.name)\n'
            'db.close()'
        )
        self.assertEqual(output, ["1", "Ada"])


    def test_json_extension_module(self):
        _, output = self.run_source(
            'import std.ext.json\n'
            "value := json.parse('{\"name\":\"Ada\",\"active\":true}')\n"
            'io.print(value.name)\n'
            'io.print(json.stringify(value))'
        )
        self.assertEqual(
            output,
            ["Ada", '{"name": "Ada", "active": true}'],
        )

    def test_filesystem_module(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            file_path = Path(directory, "notes.txt")
            source = (
                'import std.fs\n'
                f'fs.writeFile("{file_path.as_posix()}", "hello")\n'
                f'fs.appendFile("{file_path.as_posix()}", " WWScript")\n'
                f'io.print(fs.readFile("{file_path.as_posix()}"))\n'
                f'io.print(fs.isFile("{file_path.as_posix()}"))\n'
                f'fs.remove("{file_path.as_posix()}")'
            )
            _, output = self.run_source(source)
        self.assertEqual(output, ["hello WWScript", "true"])
        self.assertFalse(file_path.exists())

    def test_http_module_get(self):
        from unittest.mock import patch

        class FakeResponse:
            status = 200
            headers = {"Content-Type": "text/plain; charset=utf-8"}

            def __enter__(self):
                return self

            def __exit__(self, *arguments):
                return False

            def read(self):
                return b"hello from HTTP"

        output = []
        with patch("src.runtime._urlrequest.urlopen", return_value=FakeResponse()):
            interpreter = Interpreter(output_function=output.append)
            interpreter.interpret(parse(
                'import std.net.http\n'
                'response := http.get("https://example.test/hello")\n'
                'io.print(response.status)\n'
                'io.print(response.ok)\n'
                'io.print(response.body)'
            ))
        self.assertEqual(output, ["200", "true", "hello from HTTP"])

    def test_local_source_module_import(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "greeting.wws").write_text(
                'fn hello() { "hello from module" }',
                encoding="utf-8",
            )
            output = []
            interpreter = Interpreter(
                output_function=output.append,
                module_paths=[directory],
            )
            interpreter.interpret(parse(
                'import greeting\nio.print(greeting.hello())'
            ))
        self.assertEqual(output, ["hello from module"])

    def test_imports_module_exported_by_installed_package(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            packages_dir = Path(directory) / ".wwp" / "packages"
            package_root = packages_dir / "my-project"
            source_dir = package_root / "src"
            source_dir.mkdir(parents=True)
            (package_root / "project.toml").write_text(
                '[project]\n'
                'id = "com.example.my-project"\n'
                'name = "my-project"\n'
                'version = "1.0.0"\n'
                'entry = "src/package.wws"\n',
                encoding="utf-8",
            )
            (source_dir / "package.wws").write_text(
                'import std.{io}\n'
                'mod test { fn main() { io.print("WWP hello") } }',
                encoding="utf-8",
            )

            output = []
            interpreter = Interpreter(
                output_function=output.append,
                module_paths=[packages_dir],
            )
            interpreter.interpret(parse("import test\ntest.main()"))

        self.assertEqual(output, ["WWP hello"])

    def test_imports_installed_package_with_hyphenated_id_as_identifier(self):
        import tempfile
        from pathlib import Path

        with tempfile.TemporaryDirectory() as directory:
            packages_dir = Path(directory) / ".wwp" / "packages"
            package_root = packages_dir / "my-project"
            package_root.mkdir(parents=True)
            (package_root / "project.toml").write_text(
                '[project]\n'
                'id = "com.example.my-project"\n'
                'name = "my-project"\n'
                'version = "1.0.0"\n',
                encoding="utf-8",
            )
            (package_root / "main.wws").write_text(
                'mod test { fn main() { "hello from package" } }',
                encoding="utf-8",
            )

            output = []
            interpreter = Interpreter(
                output_function=output.append,
                module_paths=[packages_dir],
            )
            interpreter.interpret(parse(
                'import my_project\n'
                'io.print(my_project.test.main())'
            ))

        self.assertEqual(output, ["hello from package"])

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

    def test_syntax_error_in_imported_module_is_not_wrapped_as_runtime_error(self):
        import tempfile
        from pathlib import Path
        from src.parser import ParserError

        with tempfile.TemporaryDirectory() as directory:
            Path(directory, "broken.wws").write_text(
                "let value = 1 unexpected token",
                encoding="utf-8",
            )
            interpreter = Interpreter(module_paths=[directory])
            with self.assertRaises(ParserError):
                interpreter.interpret(parse("import broken"))

    def test_oop_constructor_fields_and_this_assignment(self):
        _, output = self.run_source("""
class Person {
    public name: ^str
    private age: i8 = 0

    fn Init(name, age) {
        this.name = name
        this.age = age
    }

    public fn introduce() {
        io.print(this.name)
        io.print(this.age)
    }
}
person := new Person("Ada", 32)
person.introduce()
""")
        self.assertEqual(output, ["Ada", "32"])

    def test_oop_private_field_is_not_accessible_outside(self):
        with self.assertRaisesRegex(WWSRuntimeError, "private field"):
            self.run_source("""
class Account {
    private balance: i32 = 10
    public fn getBalance() { this.balance }
}
account := new Account()
io.print(account.balance)
""")

    def test_oop_legacy_inheritance_and_polymorphic_override(self):
        _, output = self.run_source("""
class Animal {
    public name: ^str = "animal"
    fn speak() { io.print(this.name) }
}
class Dog legacy Animal {
    fn speak() { io.print("Woof!") }
}
animal := new Dog()
animal.speak()
""")
        self.assertEqual(output, ["Woof!"])

    def test_oop_inherited_constructor_and_fields(self):
        _, output = self.run_source("""
class Person {
    public name: ^str
    fn Init(name) { this.name = name }
}
class Student legacy Person {
    public grade: i8 = 5
}
student := new Student("Ada")
io.print(student.name)
io.print(student.grade)
""")
        self.assertEqual(output, ["Ada", "5"])

    def test_oop_abstract_class_requires_implementation(self):
        with self.assertRaisesRegex(WWSRuntimeError, "abstract class"):
            self.run_source("""
abstract class Shape {
    abstract fn area()
}
shape := new Shape()
""")

    def test_oop_concrete_subclass_implements_abstract_method(self):
        _, output = self.run_source("""
abstract class Shape {
    abstract fn area()
}
class Square legacy Shape {
    fn area() { 16 }
}
square := new Square()
io.print(square.area())
""")
        self.assertEqual(output, ["16"])

    def test_oop_rejects_subclass_missing_abstract_method(self):
        with self.assertRaisesRegex(WWSRuntimeError, "does not implement abstract"):
            self.run_source("""
abstract class Shape {
    abstract fn area()
}
class Square legacy Shape {
    fn side() { 4 }
}
square := new Square()
""")



    def test_oop_typed_fields_reject_wrong_value(self):
        with self.assertRaisesRegex(WWSRuntimeError, "expects i8"):
            self.run_source("""
class Counter {
    public value: i8
    fn Init(value) { this.value = value }
}
counter := new Counter("not an integer")
""")

    def test_oop_reference_typed_string_field(self):
        _, output = self.run_source("""
class User {
    public name: ^str
    fn Init(name) { this.name = name }
}
user := new User("Ada")
io.print(user.name)
""")
        self.assertEqual(output, ["Ada"])

    def test_std_result_replace_replaces_variable(self):
        _, output = self.run_source("""
name := "Old name"
std.result(name).replace("New name")
io.print(name)
""")
        self.assertEqual(output, ["New name"])

    def test_std_result_replace_checks_typed_field(self):
        with self.assertRaisesRegex(WWSRuntimeError, "expects i8"):
            self.run_source("""
class Counter {
    public value: i8 = 4
}
counter := new Counter()
std.result(counter.value).replace("wrong")
""")

if __name__ == "__main__":
    unittest.main()
