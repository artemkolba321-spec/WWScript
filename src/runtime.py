"""Tree-walking runtime for the currently supported WWScript syntax."""

from __future__ import annotations

import math as _math
import re
from datetime import datetime, timezone
from typing import Any

from . import ast


class WWSRuntimeError(Exception):
    """An error raised while executing WWScript code."""


class BackendError(Exception):
    """An unexpected Python-side failure in the interpreter backend."""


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
        return self.interpreter._execute_block(self.declaration.body, local)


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
        return self.interpreter._execute_block(self.declaration.body, local)


class WWSObject:
    def __init__(self, class_value):
        self.class_value = class_value
        self.fields: dict[str, Any] = {}

    def get_member(self, name):
        if name in self.fields:
            return self.fields[name]
        method = self.class_value.methods.get(name)
        if method is None:
            raise WWSRuntimeError(
                f"Class {self.class_value.name!r} has no member {name!r}"
            )

        def bound(*arguments):
            local = Environment(method.closure)
            local.define("this", self)
            if len(arguments) != len(method.declaration.parameters):
                raise WWSRuntimeError(
                    f"Method {name!r} expects "
                    f"{len(method.declaration.parameters)} argument(s), "
                    f"got {len(arguments)}"
                )
            for parameter, value in zip(method.declaration.parameters, arguments):
                local.define(parameter, value)
            return method.interpreter._execute_block(method.declaration.body, local)

        return bound


class WWSClass:
    def __init__(self, name, methods):
        self.name = name
        self.methods = methods

    def __call__(self, *arguments):
        if arguments:
            raise WWSRuntimeError(
                f"Class {self.name!r} has no constructor accepting arguments"
            )
        return WWSObject(self)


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
    def __init__(self, interpreter):
        self.interpreter = interpreter

    def print(self, *values):
        rendered = " ".join(self.interpreter._stringify(value) for value in values)
        rendered = self.interpreter._interpolate(rendered)
        self.interpreter.output_function(rendered)

    def read(self, prompt=""):
        return self.interpreter.input_function(str(prompt))


class _MathModule:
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


class Interpreter:
    def __init__(self, input_function=input, output_function=print):
        self.globals = Environment()
        self.input_function = input_function
        self.output_function = output_function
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
        except WWSRuntimeError:
            raise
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
        if isinstance(node, ast.ImportDeclaration):
            # std.io and std.math are installed in the global environment.
            for path in node.paths:
                if path not in (["std", "io"], ["std", "math"]):
                    raise WWSRuntimeError(
                        f"Unknown standard module {'/'.join(path)!r}"
                    )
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
            methods = {}
            for member in node.body.body:
                if not isinstance(member, ast.FunctionDeclaration):
                    raise WWSRuntimeError(
                        f"Only methods are currently supported in class {node.name!r}"
                    )
                if member.name in methods:
                    raise WWSRuntimeError(
                        f"Duplicate method {member.name!r} in class {node.name!r}"
                    )
                methods[member.name] = UserFunction(member, self.environment, self)
            return self.environment.define(node.name, WWSClass(node.name, methods))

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
            return self._get_member(value, node.property)

        if isinstance(node, ast.CallExpression):
            callee = self._evaluate(node.callee)
            arguments = [self._evaluate(argument) for argument in node.arguments]
            if not callable(callee):
                raise WWSRuntimeError(
                    f"Value of type {type(callee).__name__} is not callable"
                )
            try:
                return callee(*arguments)
            except WWSRuntimeError:
                raise
            except Exception as error:
                raise WWSRuntimeError(
                    f"Call failed: {type(error).__name__}: {error}"
                ) from error

        raise WWSRuntimeError(
            f"Unsupported expression: {type(node).__name__}"
        )

    def _get_member(self, value, name):
        if isinstance(value, Environment):
            return value.get(name)
        if isinstance(value, (_IOModule, _MathModule)):
            # Expose only explicitly defined standard-library functions.
            if name.startswith("_"):
                raise WWSRuntimeError(f"Unknown standard module member {name!r}")
            member = getattr(value, name, None)
            if member is None or not callable(member):
                raise WWSRuntimeError(
                    f"Standard module has no function {name!r}"
                )
            return member
        if isinstance(value, WWSObject):
            return value.get_member(name)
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
                        for item in value:
                            callback(item)
                        return _ChainResult()
                    except Exception as error:
                        return _ChainResult(error)
                return foreach
            if name == "except":
                return lambda callback: _ChainResult().except_(callback)
        if isinstance(value, _ChainResult):
            if name == "except":
                return value.except_
        raise WWSRuntimeError(
            f"Value of type {type(value).__name__} has no member {name!r}"
        )

    @staticmethod
    def _stringify(value):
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
