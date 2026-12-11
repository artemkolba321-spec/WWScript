"""Abstract syntax tree node definitions for WWScript."""

from dataclasses import dataclass, field
from typing import Any


@dataclass
class Program:
    body: list[Any] = field(default_factory=list)


@dataclass
class ImportDeclaration:
    # Each imported item is stored as a dotted path, e.g. ["std", "io"].
    paths: list[list[str]] = field(default_factory=list)


@dataclass
class BlockStatement:
    body: list[Any] = field(default_factory=list)


@dataclass
class VariableDeclaration:
    kind: str
    name: str
    initializer: Any
    type_annotation: str | None = None


@dataclass
class FunctionDeclaration:
    name: str
    parameters: list[str]
    body: BlockStatement
    is_async: bool = False
    visibility: str = "public"
    is_abstract: bool = False


@dataclass
class IfStatement:
    test: Any
    consequent: BlockStatement
    elif_branches: list[tuple[Any, BlockStatement]] = field(default_factory=list)
    alternate: BlockStatement | None = None


@dataclass
class ExpressionStatement:
    expression: Any


@dataclass
class Identifier:
    name: str


@dataclass
class Literal:
    value: Any
    raw: str | None = None


@dataclass
class BinaryExpression:
    left: Any
    operator: str
    right: Any


@dataclass
class UnaryExpression:
    operator: str
    argument: Any


@dataclass
class MemberExpression:
    object: Any
    property: str


@dataclass
class CallExpression:
    callee: Any
    arguments: list[Any] = field(default_factory=list)


@dataclass
class ArrowFunctionExpression:
    """An anonymous function expression, such as () => { ... }."""
    parameters: list[str]
    body: BlockStatement


@dataclass
class LambdaFunctionExpression:
    """An anonymous lambda using the explicit lambda keyword."""
    parameters: list[str]
    body: Any


@dataclass
class ConditionalExpression:
    """A ternary conditional expression: test ? consequent : alternate."""
    test: Any
    consequent: Any
    alternate: Any


@dataclass
class ObjectLiteral:
    """An object literal containing named fields."""
    fields: list[tuple[str, Any]] = field(default_factory=list)


@dataclass
class CollectionLiteral:
    """A collection literal containing ordered elements."""
    elements: list[Any] = field(default_factory=list)


@dataclass
class ModuleDeclaration:
    """A named module containing a block of declarations/statements."""
    name: str
    body: BlockStatement


@dataclass
class ClassDeclaration:
    """A class declaration with optional inheritance and abstract status."""
    name: str
    body: BlockStatement
    parent_name: str | None = None
    is_abstract: bool = False


@dataclass
class NewExpression:
    """Explicit object construction, e.g. new Ecom or new Ecom()."""
    callee: Any
    arguments: list[Any] = field(default_factory=list)


@dataclass
class ClassField:
    """A class field with an optional initializer and access visibility."""
    name: str
    type_annotation: str
    initializer: Any = None
    visibility: str = "public"


@dataclass
class ClassMethod:
    """A class method, optionally abstract, with access visibility."""
    declaration: FunctionDeclaration
    visibility: str = "public"
    is_abstract: bool = False


@dataclass
class AssignmentExpression:
    """Assignment to a variable or object member."""
    target: Any
    value: Any


@dataclass
class ReturnStatement:
    """Return a value from the current function or method."""
    value: Any
