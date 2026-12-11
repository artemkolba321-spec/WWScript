"""Tree-walking runtime for the currently supported WWScript syntax."""

from __future__ import annotations

import json as _json
import math as _math
import re
import shutil as _shutil
import sqlite3 as _sqlite3
import urllib.error as _urlerror
import urllib.parse as _urlparse
import urllib.request as _urlrequest
from datetime import datetime, timezone

try:
    import tomllib
except ModuleNotFoundError:  # Python 3.10
    import tomli as tomllib
from pathlib import Path
from typing import Any

from . import ast
from .lexer import LexerError
from .parser import ParserError, parse


class WWSRuntimeError(Exception):
    """An error raised while executing WWScript code."""


class BackendError(Exception):
    """An unexpected Python-side failure in the interpreter backend."""


class _ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


class Environment:
    def __init__(self, parent: Environment | None = None):
        self.parent = parent
        self.values: dict[str, Any] = {}
        self.constants: set[str] = set()

    def define(self, name: str, value: Any, constant: bool = False):
        if name in self.values:
            raise WWSRuntimeError(f"Name {name!r} is already declared in this scope")
        self.values[name] = value
        if constant:
            self.constants.add(name)
        return value

    def get(self, name: str):
        if name in self.values:
            return self.values[name]
        if self.parent is not None:
            return self.parent.get(name)
        raise WWSRuntimeError(f"Undefined name {name!r}")

    def assign(self, name: str, value: Any):
        if name in self.values:
            if name in self.constants:
                raise WWSRuntimeError(f"Cannot reassign constant {name!r}")
            self.values[name] = value
            return value
        if self.parent is not None:
            return self.parent.assign(name, value)
        raise WWSRuntimeError(f"Undefined name {name!r}")


class UserFunction:
    def __init__(self, declaration, closure, interpreter):
        self.declaration = declaration
        self.closure = closure
        self.interpreter = interpreter

    def __call__(self, *arguments):
        if self.declaration.is_async:
            raise WWSRuntimeError("async functions are not supported by this runtime yet")
        params = self.declaration.parameters
        if len(arguments) != len(params):
            raise WWSRuntimeError(
                f"Function {self.declaration.name!r} expects {len(params)} "
                f"argument(s), got {len(arguments)}"
            )
        local = Environment(self.closure)
        for name, value in zip(params, arguments):
            local.define(name, value)
        try:
            return self.interpreter._execute_block(self.declaration.body, local)
        except _ReturnSignal as signal:
            return signal.value


class ArrowFunction:
    def __init__(self, declaration, closure, interpreter):
        self.declaration = declaration
        self.closure = closure
        self.interpreter = interpreter

    def __call__(self, *arguments):
        params = self.declaration.parameters
        if len(arguments) != len(params):
            raise WWSRuntimeError(
                f"Callback expects {len(params)} argument(s), got {len(arguments)}"
            )
        local = Environment(self.closure)
        for name, value in zip(params, arguments):
            local.define(name, value)
        try:
            return self.interpreter._execute_block(self.declaration.body, local)
        except _ReturnSignal as signal:
            return signal.value


class LambdaFunction:
    """Callable value created by the explicit lambda keyword."""

    def __init__(self, declaration, closure, interpreter):
        self.declaration = declaration
        self.closure = closure
        self.interpreter = interpreter

    def __call__(self, *arguments):
        parameters = self.declaration.parameters
        if len(arguments) != len(parameters):
            raise WWSRuntimeError(
                f"Lambda expects {len(parameters)} argument(s), got {len(arguments)}"
            )
        local = Environment(self.closure)
        for name, value in zip(parameters, arguments):
            local.define(name, value)
        body = self.declaration.body
        if isinstance(body, ast.BlockStatement):
            try:
                return self.interpreter._execute_block(body, local)
            except _ReturnSignal as signal:
                return signal.value
        previous = getattr(self.interpreter, "environment", None)
        self.interpreter.environment = local
        try:
            return self.interpreter._evaluate(body)
        finally:
            if previous is None:
                try:
                    del self.interpreter.environment
                except AttributeError:
                    pass
            else:
                self.interpreter.environment = previous


class WWSObject:
    def __init__(self, class_value):
        self.class_value = class_value
        self.fields: dict[str, Any] = {}
        self.field_owners: dict[str, WWSClass] = {}

    def _find_member(self, name):
        current = self.class_value
        while current is not None:
            if name in current.fields:
                return "field", current, current.fields[name]
            if name in current.methods:
                return "method", current, current.methods[name]
            current = current.parent
        return None

    def get_member(self, name, access_class=None):
        found = self._find_member(name)
        if found is None:
            raise WWSRuntimeError(
                f"Class {self.class_value.name!r} has no member {name!r}"
            )
        kind, owner, member = found
        if member.visibility == "private" and access_class is not owner:
            raise WWSRuntimeError(
                f"Cannot access private {kind} {name!r} of class {owner.name!r}"
            )
        if kind == "field":
            return self.fields[name]

        def bound(*arguments):
            declaration = member
            if len(arguments) != len(declaration.parameters):
                raise WWSRuntimeError(
                    f"Method {name!r} expects {len(declaration.parameters)} "
                    f"argument(s), got {len(arguments)}"
                )
            if member.is_abstract:
                raise WWSRuntimeError(
                    f"Abstract method {name!r} has no implementation"
                )
            local = Environment(owner.closure)
            local.define("this", self)
            local.define("__wws_class__", owner)
            for parameter, value in zip(declaration.parameters, arguments):
                local.define(parameter, value)
            try:
                return owner.interpreter._execute_block(declaration.body, local)
            except _ReturnSignal as signal:
                return signal.value

        return bound

    def set_member(self, name, value, access_class=None):
        found = self._find_member(name)
        if found is None or found[0] != "field":
            raise WWSRuntimeError(
                f"Class {self.class_value.name!r} has no field {name!r}"
            )
        _, owner, field = found
        if field.visibility == "private" and access_class is not owner:
            raise WWSRuntimeError(
                f"Cannot modify private field {name!r} of class {owner.name!r}"
            )
        owner.validate_field_value(name, value)
        self.fields[name] = value
        return value


class WWSClass:
    def __init__(self, name, fields, methods, interpreter, closure,
                 parent=None, is_abstract=False):
        self.name = name
        self.fields = fields
        self.methods = methods
        self.interpreter = interpreter
        self.closure = closure
        self.parent = parent
        self.is_abstract = is_abstract

    def validate_field_value(self, name, value):
        field = self.fields[name]
        if value is None:
            return value
        annotation = field.type_annotation
        base_type = annotation[1:] if annotation.startswith("^") else annotation
        checks = {
            "str": lambda item: isinstance(item, str),
            "bool": lambda item: isinstance(item, bool),
            "i8": lambda item: isinstance(item, int) and not isinstance(item, bool) and -128 <= item <= 127,
            "i16": lambda item: isinstance(item, int) and not isinstance(item, bool) and -32768 <= item <= 32767,
            "i32": lambda item: isinstance(item, int) and not isinstance(item, bool) and -(2 ** 31) <= item < 2 ** 31,
            "i64": lambda item: isinstance(item, int) and not isinstance(item, bool) and -(2 ** 63) <= item < 2 ** 63,
            "u8": lambda item: isinstance(item, int) and not isinstance(item, bool) and 0 <= item <= 255,
            "u16": lambda item: isinstance(item, int) and not isinstance(item, bool) and 0 <= item <= 65535,
            "u32": lambda item: isinstance(item, int) and not isinstance(item, bool) and 0 <= item < 2 ** 32,
            "u64": lambda item: isinstance(item, int) and not isinstance(item, bool) and 0 <= item < 2 ** 64,
            "f32": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
            "f64": lambda item: isinstance(item, (int, float)) and not isinstance(item, bool),
        }
        checker = checks.get(base_type)
        if checker is not None and not checker(value):
            raise WWSRuntimeError(
                f"Field {name!r} of class {self.name!r} expects "
                f"{annotation}, got {type(value).__name__}"
            )
        return value

    def _all_abstract_methods(self):
        unresolved = {}
        if self.parent is not None:
            unresolved.update(self.parent._all_abstract_methods())
        for name, method in self.methods.items():
            if method.is_abstract:
                unresolved[name] = method
            else:
                unresolved.pop(name, None)
        return unresolved

    def _find_method(self, name):
        current = self
        while current is not None:
            if name in current.methods:
                return current, current.methods[name]
            current = current.parent
        return None

    def __call__(self, *arguments):
        if self.is_abstract:
            raise WWSRuntimeError(
                f"Cannot instantiate abstract class {self.name!r}"
            )
        unresolved = self._all_abstract_methods()
        if unresolved:
            names = ", ".join(sorted(unresolved))
            raise WWSRuntimeError(
                f"Class {self.name!r} does not implement abstract method(s): {names}"
            )
        instance = WWSObject(self)
        lineage = []
        current = self
        while current is not None:
            lineage.append(current)
            current = current.parent
        for owner in reversed(lineage):
            for name, field in owner.fields.items():
                instance.fields[name] = None
                instance.field_owners[name] = owner
        for owner in reversed(lineage):
            for name, field in owner.fields.items():
                value = None
                if field.initializer is not None:
                    local = Environment(owner.closure)
                    local.define("this", instance)
                    local.define("__wws_class__", owner)
                    previous = getattr(self.interpreter, "environment", None)
                    self.interpreter.environment = local
                    try:
                        value = self.interpreter._evaluate(field.initializer)
                    finally:
                        if previous is None:
                            del self.interpreter.environment
                        else:
                            self.interpreter.environment = previous
                owner.validate_field_value(name, value)
                instance.fields[name] = value
        constructor = self._find_method("Init")
        if constructor is None:
            if arguments:
                raise WWSRuntimeError(
                    f"Class {self.name!r} has no Init constructor accepting arguments"
                )
        else:
            owner, method = constructor
            if method.is_abstract:
                raise WWSRuntimeError(
                    f"Class {self.name!r} has an abstract Init constructor"
                )
            instance.get_member("Init", access_class=owner)(*arguments)
        return instance


class _ResultReference:
    """A temporary lvalue handle used by std.result(value).replace(...)."""

    def __init__(self, interpreter, target):
        self.interpreter = interpreter
        self.target = target

    def replace(self, value):
        return self.interpreter._replace_target(self.target, value)


class _ChainResult:
    """Defers callback-chain errors until an optional .except() handler."""

    def __init__(self, error=None):
        self.error = error

    def except_(self, callback):
        if self.error is not None:
            parameters = getattr(getattr(callback, "declaration", None), "parameters", None)
            if parameters is not None and len(parameters) == 0:
                callback()
            else:
                callback(self.error)
            self.error = None
        return self


class _IOModule:
    __wws_members__ = {"print", "read"}

    def __init__(self, interpreter):
        self.interpreter = interpreter

    def print(self, *values):
        rendered = " ".join(self.interpreter._stringify(value) for value in values)
        rendered = self.interpreter._interpolate(rendered)
        self.interpreter.output_function(rendered)

    def read(self, prompt=""):
        return self.interpreter.input_function(str(prompt))


class _MathModule:
    __wws_members__ = {"round", "ceil", "floor", "taimstamptz"}

    @staticmethod
    def round(value):
        return round(value)

    @staticmethod
    def ceil(value):
        return _math.ceil(value)

    @staticmethod
    def floor(value):
        return _math.floor(value)

    @staticmethod
    def taimstamptz():
        return datetime.now(timezone.utc).isoformat()


class _RegexModule:
    __wws_members__ = {"match", "search", "findall", "replace", "split"}

    @staticmethod
    def match(pattern, text):
        return re.match(str(pattern), str(text)) is not None

    @staticmethod
    def search(pattern, text):
        result = re.search(str(pattern), str(text))
        if result is None:
            return None
        return {
            "match": result.group(0),
            "start": result.start(),
            "end": result.end(),
            "groups": list(result.groups()),
        }

    @staticmethod
    def findall(pattern, text):
        return re.findall(str(pattern), str(text))

    @staticmethod
    def replace(pattern, replacement, text, count=0):
        return re.sub(str(pattern), str(replacement), str(text), count=int(count))

    @staticmethod
    def split(pattern, text, maxsplit=0):
        return re.split(str(pattern), str(text), maxsplit=int(maxsplit))


class _SQLiteCursor:
    __wws_members__ = {"fetchone", "fetchall", "rowcount", "lastrowid", "close"}

    def __init__(self, cursor):
        self._cursor = cursor

    @staticmethod
    def _row_to_value(row):
        return None if row is None else dict(row)

    def fetchone(self):
        return self._row_to_value(self._cursor.fetchone())

    def fetchall(self):
        return [self._row_to_value(row) for row in self._cursor.fetchall()]

    @property
    def rowcount(self):
        return self._cursor.rowcount

    @property
    def lastrowid(self):
        return self._cursor.lastrowid

    def close(self):
        self._cursor.close()


class _SQLiteConnection:
    __wws_members__ = {
        "execute", "executemany", "executescript", "commit",
        "rollback", "close", "cursor",
    }

    def __init__(self, connection):
        self._connection = connection

    @staticmethod
    def _parameters(parameters):
        if parameters is None:
            return ()
        if isinstance(parameters, (list, tuple, dict)):
            return parameters
        raise WWSRuntimeError("SQLite parameters must be an Array or object")

    def execute(self, sql, parameters=None):
        cursor = self._connection.execute(
            str(sql), self._parameters(parameters)
        )
        return _SQLiteCursor(cursor)

    def executemany(self, sql, rows):
        cursor = self._connection.executemany(str(sql), rows)
        return _SQLiteCursor(cursor)

    def executescript(self, sql):
        return _SQLiteCursor(self._connection.executescript(str(sql)))

    def commit(self):
        self._connection.commit()

    def rollback(self):
        self._connection.rollback()

    def close(self):
        self._connection.close()

    def cursor(self):
        return _SQLiteCursor(self._connection.cursor())


class _SQLiteModule:
    __wws_members__ = {"connect"}

    @staticmethod
    def connect(database, timeout=5.0):
        connection = _sqlite3.connect(str(database), timeout=float(timeout))
        connection.row_factory = _sqlite3.Row
        return _SQLiteConnection(connection)




class _JSONModule:
    __wws_members__ = {"parse", "stringify"}

    @staticmethod
    def parse(text):
        return _json.loads(str(text))

    @staticmethod
    def stringify(value, indent=None):
        options = {"ensure_ascii": False}
        if indent is not None:
            options["indent"] = int(indent)
        return _json.dumps(value, **options)


class _FileSystemModule:
    __wws_members__ = {
        "readFile", "writeFile", "appendFile", "exists", "isFile", "isDir",
        "mkdir", "listDir", "remove", "copy", "move", "join",
    }

    @staticmethod
    def readFile(path, encoding="utf-8"):
        return Path(str(path)).expanduser().read_text(encoding=str(encoding))

    @staticmethod
    def writeFile(path, content, encoding="utf-8"):
        Path(str(path)).expanduser().write_text(
            str(content), encoding=str(encoding)
        )

    @staticmethod
    def appendFile(path, content, encoding="utf-8"):
        with Path(str(path)).expanduser().open(
            "a", encoding=str(encoding), newline=""
        ) as file:
            file.write(str(content))

    @staticmethod
    def exists(path):
        return Path(str(path)).expanduser().exists()

    @staticmethod
    def isFile(path):
        return Path(str(path)).expanduser().is_file()

    @staticmethod
    def isDir(path):
        return Path(str(path)).expanduser().is_dir()

    @staticmethod
    def mkdir(path, recursive=True):
        target = Path(str(path)).expanduser()
        target.mkdir(parents=bool(recursive), exist_ok=True)

    @staticmethod
    def listDir(path="."):
        target = Path(str(path)).expanduser()
        return sorted(item.name for item in target.iterdir())

    @staticmethod
    def remove(path, recursive=False):
        target = Path(str(path)).expanduser()
        if target.is_dir() and not target.is_symlink():
            if recursive:
                _shutil.rmtree(target)
            else:
                target.rmdir()
        else:
            target.unlink()

    @staticmethod
    def copy(source, destination):
        source_path = Path(str(source)).expanduser()
        destination_path = Path(str(destination)).expanduser()
        if source_path.is_dir():
            _shutil.copytree(source_path, destination_path)
        else:
            _shutil.copy2(source_path, destination_path)

    @staticmethod
    def move(source, destination):
        _shutil.move(str(Path(str(source)).expanduser()),
                     str(Path(str(destination)).expanduser()))

    @staticmethod
    def join(*parts):
        if not parts:
            return ""
        return str(Path(str(parts[0])).joinpath(*(str(part) for part in parts[1:])))


class _HTTPModule:
    __wws_members__ = {"request", "get", "post", "put", "patch", "delete"}

    @staticmethod
    def request(method, url, headers=None, body=None, timeout=10):
        method = str(method).upper()
        url = str(url)
        parsed = _urlparse.urlsplit(url)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise WWSRuntimeError("HTTP URL must use the http:// or https:// scheme")

        request_headers = {}
        if headers is not None:
            if not isinstance(headers, dict):
                raise WWSRuntimeError("HTTP headers must be an object")
            request_headers = {
                str(key): str(value) for key, value in headers.items()
            }

        payload = None
        if body is not None:
            if isinstance(body, (dict, list)):
                payload = _json.dumps(body, ensure_ascii=False).encode("utf-8")
                request_headers.setdefault("Content-Type", "application/json")
            elif isinstance(body, str):
                payload = body.encode("utf-8")
            else:
                raise WWSRuntimeError(
                    "HTTP body must be a string, object, Array, or null"
                )

        request = _urlrequest.Request(
            url,
            data=payload,
            headers=request_headers,
            method=method,
        )

        try:
            response = _urlrequest.urlopen(request, timeout=float(timeout))
        except _urlerror.HTTPError as error:
            response = error

        with response:
            status = int(response.status)
            response_headers = {
                str(key): str(value) for key, value in response.headers.items()
            }
            response_body = response.read().decode("utf-8", errors="replace")

        return {
            "status": status,
            "ok": 200 <= status < 300,
            "headers": response_headers,
            "body": response_body,
        }

    @staticmethod
    def get(url, headers=None, timeout=10):
        return _HTTPModule.request("GET", url, headers, None, timeout)

    @staticmethod
    def post(url, body=None, headers=None, timeout=10):
        return _HTTPModule.request("POST", url, headers, body, timeout)

    @staticmethod
    def put(url, body=None, headers=None, timeout=10):
        return _HTTPModule.request("PUT", url, headers, body, timeout)

    @staticmethod
    def patch(url, body=None, headers=None, timeout=10):
        return _HTTPModule.request("PATCH", url, headers, body, timeout)

    @staticmethod
    def delete(url, headers=None, timeout=10):
        return _HTTPModule.request("DELETE", url, headers, None, timeout)


class Interpreter:
    def __init__(
        self,
        input_function=input,
        output_function=print,
        module_paths=None,
    ):
        self.globals = Environment()
        self.input_function = input_function
        self.output_function = output_function
        self.module_paths = [
            Path(path).expanduser().resolve() for path in (module_paths or [])
        ]
        self._module_cache = {}
        self._package_cache = {}
        self._sqlite_module = _SQLiteModule()
        self._regex_module = _RegexModule()
        self._json_module = _JSONModule()
        self._fs_module = _FileSystemModule()
        self._http_module = _HTTPModule()
        self.globals.define("Array", self._array)
        self.globals.define("io", _IOModule(self))
        self.globals.define("math", _MathModule())

    @staticmethod
    def _array(value=None):
        if value is None:
            return []
        if isinstance(value, list):
            return list(value)
        if isinstance(value, (str, bytes)):
            return [value]
        try:
            return list(value)
        except TypeError:
            return [value]

    def interpret(self, program: ast.Program):
        try:
            return self._execute_block(ast.BlockStatement(program.body), self.globals)
        except (WWSRuntimeError, LexerError, ParserError):
            raise
        except _ReturnSignal as signal:
            raise WWSRuntimeError("return can only be used inside a function or method") from signal
        except Exception as error:
            raise BackendError(
                f"Backend Error: {type(error).__name__}: {error}"
            ) from error

    def _execute_block(self, block, environment):
        previous = getattr(self, "environment", None)
        self.environment = environment
        try:
            result = None
            for statement in block.body:
                result = self._execute(statement)
            return result
        finally:
            if previous is None:
                try:
                    del self.environment
                except AttributeError:
                    pass
            else:
                self.environment = previous

    def _execute(self, node):
        if isinstance(node, ast.ReturnStatement):
            raise _ReturnSignal(self._evaluate(node.value))

        if isinstance(node, ast.ImportDeclaration):
            for path in node.paths:
                module = self._builtin_module(path)
                if module is None:
                    module = self._load_source_module(path)
                alias = path[-1]
                if alias in self.environment.values:
                    if self.environment.values[alias] is module:
                        continue
                    raise WWSRuntimeError(
                        f"Name {alias!r} is already declared in this scope"
                    )
                self.environment.define(alias, module)
            return None

        if isinstance(node, ast.VariableDeclaration):
            value = self._evaluate(node.initializer)
            return self.environment.define(
                node.name, value, constant=(node.kind == "const")
            )

        if isinstance(node, ast.FunctionDeclaration):
            function = UserFunction(node, self.environment, self)
            return self.environment.define(node.name, function)

        if isinstance(node, ast.ClassDeclaration):
            parent = None
            if node.parent_name is not None:
                parent = self.environment.get(node.parent_name)
                if not isinstance(parent, WWSClass):
                    raise WWSRuntimeError(
                        f"Parent {node.parent_name!r} must be a class"
                    )
            fields = {}
            methods = {}
            for member in node.body.body:
                if isinstance(member, ast.ClassField):
                    if member.name in fields or member.name in methods:
                        raise WWSRuntimeError(
                            f"Duplicate class member {member.name!r} in {node.name!r}"
                        )
                    fields[member.name] = member
                elif isinstance(member, ast.FunctionDeclaration):
                    name = member.name
                    if name in fields or name in methods:
                        raise WWSRuntimeError(
                            f"Duplicate class member {name!r} in {node.name!r}"
                        )
                    if member.is_abstract and not node.is_abstract:
                        raise WWSRuntimeError(
                            f"Abstract method {name!r} requires an abstract class"
                        )
                    methods[name] = member
                else:
                    raise WWSRuntimeError(
                        f"Unsupported member in class {node.name!r}"
                    )
            if parent is not None:
                for name in parent.fields:
                    if name in fields:
                        raise WWSRuntimeError(
                            f"Field {name!r} cannot be redeclared in subclass {node.name!r}"
                        )
                    if name in methods:
                        raise WWSRuntimeError(
                            f"Method {name!r} cannot replace inherited field in subclass {node.name!r}"
                        )
                for name in parent.methods:
                    if name in fields:
                        raise WWSRuntimeError(
                            f"Field {name!r} cannot replace inherited method in subclass {node.name!r}"
                        )
            class_value = WWSClass(
                node.name, fields, methods, self, self.environment,
                parent, node.is_abstract
            )
            return self.environment.define(node.name, class_value)

        if isinstance(node, ast.ModuleDeclaration):
            module_environment = Environment(self.environment)
            self._execute_block(node.body, module_environment)
            return self.environment.define(node.name, module_environment)

        if isinstance(node, ast.BlockStatement):
            return self._execute_block(node, Environment(self.environment))

        if isinstance(node, ast.IfStatement):
            if self._evaluate(node.test):
                return self._execute_block(
                    node.consequent, Environment(self.environment)
                )
            for test, body in node.elif_branches:
                if self._evaluate(test):
                    return self._execute_block(body, Environment(self.environment))
            if node.alternate is not None:
                return self._execute_block(
                    node.alternate, Environment(self.environment)
                )
            return None

        if isinstance(node, ast.ExpressionStatement):
            result = self._evaluate(node.expression)
            if isinstance(result, _ChainResult) and result.error is not None:
                raise WWSRuntimeError(
                    f"Unhandled callback error: {result.error}"
                ) from result.error
            return result

        raise WWSRuntimeError(
            f"Unsupported statement: {type(node).__name__}"
        )

    def _builtin_module(self, path):
        normalized = tuple(path)
        if normalized == ("std", "io"):
            return self.globals.get("io")
        if normalized == ("std", "math"):
            return self.globals.get("math")
        if normalized == ("std", "ext", "rexexp"):
            return self._regex_module
        if normalized == ("std", "ext", "json"):
            return self._json_module
        if normalized == ("std", "fs"):
            return self._fs_module
        if normalized == ("std", "net", "http"):
            return self._http_module
        if normalized == ("sqlite3",):
            return self._sqlite_module
        if path and path[0] == "std":
            raise WWSRuntimeError(
                f"Unknown standard module {'.'.join(path)!r}"
            )
        return None

    def _find_module_source(self, path):
        relative = Path(*path)
        candidates = []
        for root in self.module_paths:
            candidates.extend([
                root / relative.with_suffix(".wws"),
                root / relative / "main.wws",
                root / relative / "src" / "main.wws",
            ])
            if len(path) == 1:
                package_root = root / path[0]
                manifest = package_root / "project.toml"
                entry = "main.wws"
                if manifest.is_file():
                    try:
                        manifest_text = manifest.read_text(encoding="utf-8")
                        match = re.search(
                            r'(?m)^\s*entry\s*=\s*"([^"]+)"',
                            manifest_text,
                        )
                        if match:
                            entry = match.group(1)
                    except OSError:
                        pass
                entry_candidate = (package_root / entry).resolve()
                package_resolved = package_root.resolve()
                if (
                    entry_candidate != package_resolved
                    and package_resolved in entry_candidate.parents
                ):
                    candidates.insert(0, entry_candidate)
        for candidate in candidates:
            try:
                resolved = candidate.resolve()
                if resolved.is_file():
                    return resolved
            except OSError:
                continue
        return None

    def _package_manifest(self, package_root):
        manifest_path = package_root / "project.toml"
        if not manifest_path.is_file():
            return {}
        try:
            return tomllib.loads(manifest_path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            return {}

    def _package_entry_path(self, package_root):
        manifest = self._package_manifest(package_root)
        project = manifest.get("project", {})
        entry = project.get("entry", "main.wws") if isinstance(project, dict) else "main.wws"
        if (
            not isinstance(entry, str)
            or not entry.endswith(".wws")
            or Path(entry).is_absolute()
            or "\\" in entry
            or ".." in Path(entry).parts
        ):
            return None
        root = package_root.resolve()
        candidate = (root / entry).resolve()
        if candidate == root or root not in candidate.parents or not candidate.is_file():
            return None
        return candidate

    @staticmethod
    def _valid_import_alias(value):
        if not isinstance(value, str):
            return None
        alias = value.replace("-", "_")
        if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", alias):
            return alias
        return None

    def _package_roots(self):
        seen = set()
        for search_root in self.module_paths:
            try:
                children = search_root.iterdir()
            except OSError:
                continue
            for package_root in children:
                try:
                    if (
                        package_root.is_symlink()
                        or not package_root.is_dir()
                        or not (
                            (package_root / "project.toml").is_file()
                            or (package_root / "main.wws").is_file()
                        )
                    ):
                        continue
                    resolved = package_root.resolve()
                except OSError:
                    continue
                key = str(resolved)
                if key not in seen:
                    seen.add(key)
                    yield resolved

    def _package_aliases(self, package_root):
        manifest = self._package_manifest(package_root)
        project = manifest.get("project", {})
        values = [package_root.name]
        if isinstance(project, dict):
            values.extend([
                project.get("name"),
                str(project.get("id", "")).rsplit(".", 1)[-1]
                if project.get("id") else None,
            ])
        return {
            alias
            for alias in (self._valid_import_alias(value) for value in values)
            if alias is not None
        }

    def _find_package_by_alias(self, alias):
        matches = [
            package_root
            for package_root in self._package_roots()
            if alias in self._package_aliases(package_root)
            and self._package_entry_path(package_root) is not None
        ]
        if len(matches) > 1:
            names = ", ".join(sorted(path.name for path in matches))
            raise WWSRuntimeError(
                f"Package import alias {alias!r} is ambiguous: {names}"
            )
        return matches[0] if matches else None

    def _find_package_export(self, module_name):
        matches = []
        for package_root in self._package_roots():
            entry_path = self._package_entry_path(package_root)
            if entry_path is None:
                continue
            try:
                program = parse(entry_path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, LexerError, ParserError):
                continue
            if any(
                isinstance(statement, ast.ModuleDeclaration)
                and statement.name == module_name
                for statement in program.body
            ):
                matches.append((package_root, entry_path))
        if len(matches) > 1:
            names = ", ".join(sorted(root.name for root, _ in matches))
            raise WWSRuntimeError(
                f"Module {module_name!r} is exported by multiple installed packages: {names}"
            )
        return matches[0] if matches else None

    def _load_package_entry(self, package_root, entry_path):
        cache_key = str(entry_path.resolve())
        cached = self._package_cache.get(cache_key)
        if cached is not None:
            return cached

        package_environment = Environment(self.globals)
        self._package_cache[cache_key] = package_environment
        previous_paths = self.module_paths
        self.module_paths = [package_root.resolve(), *previous_paths]
        try:
            source = entry_path.read_text(encoding="utf-8")
            program = parse(source)
            self._execute_block(
                ast.BlockStatement(program.body), package_environment
            )
        except Exception:
            self._package_cache.pop(cache_key, None)
            raise
        finally:
            self.module_paths = previous_paths
        return package_environment

    def _load_source_module(self, path):
        module_name = ".".join(path)
        cached = self._module_cache.get(module_name)
        if cached is not None:
            return cached

        source_path = self._find_module_source(path)
        if source_path is not None:
            module_environment = Environment(self.globals)
            self._module_cache[module_name] = module_environment
            try:
                source = source_path.read_text(encoding="utf-8")
                program = parse(source)
                self._execute_block(
                    ast.BlockStatement(program.body), module_environment
                )
            except Exception:
                self._module_cache.pop(module_name, None)
                raise
            return module_environment

        if len(path) == 1:
            package_root = self._find_package_by_alias(path[0])
            if package_root is not None:
                entry_path = self._package_entry_path(package_root)
                if entry_path is not None:
                    module_environment = self._load_package_entry(
                        package_root, entry_path
                    )
                    self._module_cache[module_name] = module_environment
                    return module_environment

            exported_package = self._find_package_export(path[0])
            if exported_package is not None:
                package_root, entry_path = exported_package
                package_environment = self._load_package_entry(
                    package_root, entry_path
                )
                module_environment = package_environment.get(path[0])
                if not isinstance(module_environment, Environment):
                    raise WWSRuntimeError(
                        f"Package {package_root.name!r} no longer exports "
                        f"module {path[0]!r}"
                    )
                self._module_cache[module_name] = module_environment
                return module_environment

        raise WWSRuntimeError(
            f"Module {module_name!r} was not found. "
            "Install the package with WWPode or add its source directory "
            "to the module search path."
        )

    def _evaluate(self, node):
        if isinstance(node, ast.Literal):
            return node.value

        if isinstance(node, ast.Identifier):
            return self.environment.get(node.name)

        if isinstance(node, ast.NewExpression):
            class_value = self._evaluate(node.callee)
            if not isinstance(class_value, WWSClass):
                raise WWSRuntimeError(
                    f"Value after 'new' must be a class, got {type(class_value).__name__}"
                )
            arguments = [self._evaluate(argument) for argument in node.arguments]
            return class_value(*arguments)

        if isinstance(node, ast.ObjectLiteral):
            return {key: self._evaluate(value) for key, value in node.fields}

        if isinstance(node, ast.CollectionLiteral):
            return [self._evaluate(value) for value in node.elements]

        if isinstance(node, ast.ArrowFunctionExpression):
            return ArrowFunction(node, self.environment, self)

        if isinstance(node, ast.LambdaFunctionExpression):
            return LambdaFunction(node, self.environment, self)

        if isinstance(node, ast.ConditionalExpression):
            branch = node.consequent if self._evaluate(node.test) else node.alternate
            return self._evaluate(branch)

        if isinstance(node, ast.UnaryExpression):
            value = self._evaluate(node.argument)
            if node.operator == "!":
                return not value
            if node.operator == "-":
                return -value
            raise WWSRuntimeError(f"Unknown unary operator {node.operator!r}")

        if isinstance(node, ast.BinaryExpression):
            left = self._evaluate(node.left)
            if node.operator == "&&":
                return bool(left) and bool(self._evaluate(node.right))
            if node.operator == "||":
                return bool(left) or bool(self._evaluate(node.right))
            right = self._evaluate(node.right)
            operations = {
                "+": lambda: left + right,
                "-": lambda: left - right,
                "*": lambda: left * right,
                "/": lambda: left / right,
                "%": lambda: left % right,
                "==": lambda: left == right,
                "!=": lambda: left != right,
                "<": lambda: left < right,
                "<=": lambda: left <= right,
                ">": lambda: left > right,
                ">=": lambda: left >= right,
            }
            try:
                return operations[node.operator]()
            except KeyError as error:
                raise WWSRuntimeError(
                    f"Unknown binary operator {node.operator!r}"
                ) from error
            except (TypeError, ZeroDivisionError) as error:
                raise WWSRuntimeError(str(error)) from error

        if isinstance(node, ast.MemberExpression):
            value = self._evaluate(node.object)
            access_class = self._current_class_context()
            return self._get_member(value, node.property, access_class)

        if isinstance(node, ast.AssignmentExpression):
            value = self._evaluate(node.value)
            if isinstance(node.target, ast.Identifier):
                return self.environment.assign(node.target.name, value)
            if isinstance(node.target, ast.MemberExpression):
                target_object = self._evaluate(node.target.object)
                if isinstance(target_object, WWSObject):
                    return target_object.set_member(
                        node.target.property, value, self._current_class_context()
                    )
                if isinstance(target_object, dict):
                    target_object[node.target.property] = value
                    return value
                raise WWSRuntimeError("Assignment target does not support fields")
            raise WWSRuntimeError("Invalid assignment target")

        if isinstance(node, ast.CallExpression):
            if (
                isinstance(node.callee, ast.MemberExpression)
                and node.callee.property == "result"
                and isinstance(node.callee.object, ast.Identifier)
                and node.callee.object.name == "std"
            ):
                if len(node.arguments) != 1:
                    raise WWSRuntimeError(
                        "std.result() expects exactly one variable or field"
                    )
                target = node.arguments[0]
                if not isinstance(target, (ast.Identifier, ast.MemberExpression)):
                    raise WWSRuntimeError(
                        "std.result() expects a variable or object field"
                    )
                return _ResultReference(self, target)
            callee = self._evaluate(node.callee)
            arguments = [self._evaluate(argument) for argument in node.arguments]
            if not callable(callee):
                raise WWSRuntimeError(
                    f"Value of type {type(callee).__name__} is not callable"
                )
            try:
                return callee(*arguments)
            except (WWSRuntimeError, LexerError, ParserError):
                raise
            except Exception as error:
                raise WWSRuntimeError(
                    f"Call failed: {type(error).__name__}: {error}"
                ) from error

        raise WWSRuntimeError(
            f"Unsupported expression: {type(node).__name__}"
        )

    def _replace_target(self, target, value):
        if isinstance(target, ast.Identifier):
            return self.environment.assign(target.name, value)
        if isinstance(target, ast.MemberExpression):
            target_object = self._evaluate(target.object)
            if isinstance(target_object, WWSObject):
                return target_object.set_member(
                    target.property, value, self._current_class_context()
                )
            if isinstance(target_object, dict):
                target_object[target.property] = value
                return value
        raise WWSRuntimeError(
            "std.result(...).replace() requires a variable or object field"
        )

    def _current_class_context(self):
        try:
            return self.environment.get("__wws_class__")
        except (WWSRuntimeError, AttributeError):
            return None

    def _get_member(self, value, name, access_class=None):
        if isinstance(value, Environment):
            return value.get(name)
        if isinstance(value, (
            _IOModule, _MathModule, _RegexModule, _SQLiteModule,
            _SQLiteConnection, _SQLiteCursor, _JSONModule,
            _FileSystemModule, _HTTPModule,
        )):
            allowed = getattr(value, "__wws_members__", set())
            if name not in allowed:
                raise WWSRuntimeError(
                    f"Module or object has no member {name!r}"
                )
            return getattr(value, name)
        if isinstance(value, WWSObject):
            return value.get_member(name, access_class)
        if isinstance(value, dict):
            if name in value:
                return value[name]
            raise WWSRuntimeError(f"Object has no field {name!r}")
        if isinstance(value, list):
            if name == "add":
                return value.append
            if name == "foreach":
                def foreach(callback):
                    try:
                        parameters = getattr(
                            getattr(callback, "declaration", None),
                            "parameters",
                            None,
                        )
                        for item in value:
                            if parameters is not None and len(parameters) == 0:
                                callback()
                            else:
                                callback(item)
                        return _ChainResult()
                    except Exception as error:
                        return _ChainResult(error)
                return foreach
            if name == "except":
                return lambda callback: _ChainResult().except_(callback)
        if isinstance(value, _ResultReference):
            if name == "replace":
                return value.replace
        if isinstance(value, _ChainResult):
            if name == "except":
                return value.except_
        raise WWSRuntimeError(
            f"Value of type {type(value).__name__} has no member {name!r}"
        )

    @staticmethod
    def _stringify(value):
        if value is True:
            return "true"
        if value is False:
            return "false"
        if value is None:
            return "null"
        if isinstance(value, list):
            return "[" + ", ".join(Interpreter._stringify(item) for item in value) + "]"
        if isinstance(value, dict):
            return "{" + ", ".join(
                f"{key}: {Interpreter._stringify(item)}"
                for key, item in value.items()
            ) + "}"
        return str(value)

    def _interpolate(self, text):
        pattern = re.compile(r"\^\(([A-Za-z_][A-Za-z0-9_]*)\)")

        def replace(match):
            try:
                return self._stringify(self.environment.get(match.group(1)))
            except (WWSRuntimeError, AttributeError):
                return match.group(0)

        return pattern.sub(replace, text)
