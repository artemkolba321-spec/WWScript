"""Recursive-descent parser for the currently supported WWScript subset."""

from . import ast
from .lexer import tokenize


class ParserError(Exception):
    """Raised when a token sequence does not match the supported grammar."""


_PRECEDENCE = {
    "||": 1,
    "&&": 2,
    "==": 3, "!=": 3,
    "<": 4, "<=": 4, ">": 4, ">=": 4,
    "+": 5, "-": 5,
    "*": 6, "/": 6, "%": 6,
}


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.position = 0

    def _current(self):
        return self.tokens[self.position]

    def _at(self, value):
        return self._current().value == value

    def _advance(self):
        token = self._current()
        if token.kind != "EOF":
            self.position += 1
        return token

    def _match(self, value):
        if self._at(value):
            return self._advance()
        return None

    def _expect(self, value):
        token = self._match(value)
        if token is None:
            current = self._current()
            raise ParserError(
                f"Expected {value!r}, got {current.value!r} "
                f"at {current.line}:{current.column}"
            )
        return token

    def _expect_kind(self, kind, description=None):
        token = self._current()
        if token.kind != kind:
            expected = description or kind.lower()
            raise ParserError(
                f"Expected {expected}, got {token.value!r} "
                f"at {token.line}:{token.column}"
            )
        return self._advance()

    def _import_name(self):
        token = self._current()
        if token.kind not in ("IDENTIFIER", "KEYWORD"):
            raise ParserError(
                f"Expected import name, got {token.value!r} "
                f"at {token.line}:{token.column}"
            )
        return self._advance().value

    def _append_statement(self, body, terminator=None):
        body.append(self._statement())
        current = self._current()
        previous = self.tokens[self.position - 1]
        if (current.kind != "EOF" and current.value != terminator
                and current.line == previous.line):
            raise ParserError(
                f"Unexpected token {current.value!r} after statement "
                f"at {current.line}:{current.column}"
            )

    def parse(self):
        body = []
        while self._current().kind != "EOF":
            self._append_statement(body)
        return ast.Program(body)

    def _statement(self):
        if self._at("return"):
            self._advance()
            return ast.ReturnStatement(self._expression())
        if self._at("import"):
            return self._import_declaration()
        if self._at("mod"):
            return self._module_declaration()
        if self._at("abstract") and self.tokens[self.position + 1].value == "class":
            self._advance()
            return self._class_declaration(is_abstract=True)
        if self._at("class"):
            return self._class_declaration()
        if self._at("let") or self._at("const"):
            return self._variable_declaration()
        if (self._current().kind == "IDENTIFIER"
                and self.tokens[self.position + 1].value == ":="):
            return self._short_variable_declaration()
        if self._at("async") and self.tokens[self.position + 1].value == "fn":
            self._advance()
            return self._function_declaration(is_async=True)
        if self._at("fn"):
            return self._function_declaration()
        if self._at("if"):
            return self._if_statement()
        if self._at("{"):
            return self._block()
        return ast.ExpressionStatement(self._expression())

    def _import_declaration(self):
        self._expect("import")
        paths = []

        while True:
            prefix = [self._import_name()]

            while self._match("."):
                if self._match("{"):
                    grouped_names = [self._import_name()]
                    while self._match(","):
                        grouped_names.append(self._import_name())
                    self._expect("}")
                    paths.extend([prefix + [name] for name in grouped_names])
                    break
                prefix.append(self._import_name())
            else:
                paths.append(prefix)

            if not self._match(","):
                break

        return ast.ImportDeclaration(paths)

    def _class_declaration(self, is_abstract=False):
        """Parse a class with optional legacy inheritance."""
        self._expect("class")
        name = self._expect_kind("IDENTIFIER", "class name").value
        parent_name = None
        if self._match("legacy"):
            parent_name = self._expect_kind(
                "IDENTIFIER", "parent class name after 'legacy'"
            ).value
        self._expect("{")
        members = []
        while not self._at("}"):
            if self._current().kind == "EOF":
                token = self._current()
                raise ParserError(
                    f"Unterminated class body at {token.line}:{token.column}"
                )
            visibility = "public"
            has_visibility = False
            if self._at("public") or self._at("private"):
                visibility = self._advance().value
                has_visibility = True
            is_abstract_member = bool(self._match("abstract"))
            if self._at("fn"):
                declaration = self._function_declaration(
                    allow_missing_body=is_abstract_member
                )
                declaration.visibility = visibility
                declaration.is_abstract = is_abstract_member
                members.append(declaration)
            elif is_abstract_member:
                current = self._current()
                raise ParserError(
                    f"Expected 'fn' after 'abstract', got {current.value!r} "
                    f"at {current.line}:{current.column}"
                )
            else:
                if visibility == "public" and self._current().kind != "IDENTIFIER":
                    current = self._current()
                    raise ParserError(
                        f"Expected class field or method, got {current.value!r} "
                        f"at {current.line}:{current.column}"
                    )
                if not has_visibility:
                    current = self._current()
                    raise ParserError(
                        f"Class field requires 'public' or 'private' at "
                        f"{current.line}:{current.column}"
                    )
                field_name = self._expect_kind("IDENTIFIER", "field name").value
                self._expect(":")
                reference_prefix = "^" if self._match("^") else ""
                field_type = self._expect_kind("IDENTIFIER", "field type").value
                initializer = self._expression() if self._match("=") else None
                members.append(ast.ClassField(
                    field_name, reference_prefix + field_type,
                    initializer, visibility
                ))
            current = self._current()
            previous = self.tokens[self.position - 1]
            if (current.kind != "EOF" and current.value != "}"
                    and current.line == previous.line):
                raise ParserError(
                    f"Unexpected token {current.value!r} after class member "
                    f"at {current.line}:{current.column}"
                )
        self._expect("}")
        return ast.ClassDeclaration(
            name, ast.BlockStatement(members), parent_name, is_abstract
        )

    def _module_declaration(self):
        """Parse a named module declaration: mod name { ... }."""
        self._expect("mod")
        name = self._expect_kind("IDENTIFIER", "module name").value
        body = self._block()
        return ast.ModuleDeclaration(name, body)

    def _variable_declaration(self):
        kind = self._advance().value
        name = self._expect_kind("IDENTIFIER", "variable name").value
        type_annotation = None
        if self._match(":"):
            reference_prefix = "^" if self._match("^") else ""
            type_name = self._expect_kind("IDENTIFIER", "type name").value
            type_annotation = reference_prefix + type_name
        self._expect("=")
        return ast.VariableDeclaration(
            kind, name, self._expression(), type_annotation
        )

    def _short_variable_declaration(self):
        name = self._expect_kind("IDENTIFIER", "variable name").value
        self._expect(":=")
        return ast.VariableDeclaration("let", name, self._expression())

    def _function_declaration(self, is_async=False, allow_missing_body=False):
        self._expect("fn")
        name = self._expect_kind("IDENTIFIER", "function name").value
        self._expect("(")
        parameters = []
        if not self._at(")"):
            while True:
                parameters.append(
                    self._expect_kind("IDENTIFIER", "parameter name").value
                )
                if not self._match(","):
                    break
        self._expect(")")
        body = None if allow_missing_body and not self._at("{") else self._block()
        return ast.FunctionDeclaration(name, parameters, body, is_async)

    def _block(self):
        self._expect("{")
        body = []
        while not self._at("}"):
            if self._current().kind == "EOF":
                token = self._current()
                raise ParserError(
                    f"Unterminated block at {token.line}:{token.column}"
                )
            self._append_statement(body, terminator="}")
        self._expect("}")
        return ast.BlockStatement(body)

    def _if_statement(self):
        self._expect("if")
        test = self._expression()
        consequent = self._block()
        elif_branches = []
        while self._match("elif"):
            test = self._expression()
            elif_branches.append((test, self._block()))
        alternate = self._block() if self._match("else") else None
        return ast.IfStatement(test, consequent, elif_branches, alternate)

    def _expression(self, min_precedence=1):
        left = self._unary()
        while True:
            operator = self._current().value
            precedence = _PRECEDENCE.get(operator, 0)
            if precedence < min_precedence:
                break
            self._advance()
            right = self._expression(precedence + 1)
            left = ast.BinaryExpression(left, operator, right)
        if min_precedence == 1 and self._match("?"):
            consequent = self._expression()
            self._expect(":")
            alternate = self._expression()
            left = ast.ConditionalExpression(left, consequent, alternate)
        if min_precedence == 1 and self._match("="):
            if not isinstance(left, (ast.Identifier, ast.MemberExpression)):
                raise ParserError("Invalid assignment target")
            left = ast.AssignmentExpression(left, self._expression())
        return left

    def _unary(self):
        if self._at("!") or self._at("-"):
            operator = self._advance().value
            return ast.UnaryExpression(operator, self._unary())
        return self._postfix()

    def _postfix(self):
        expression = self._primary()
        while True:
            if self._match("."):
                member = self._current()
                if member.kind not in ("IDENTIFIER", "KEYWORD"):
                    raise ParserError(
                        f"Expected member name, got {member.value!r} "
                        f"at {member.line}:{member.column}"
                    )
                property_name = self._advance().value
                expression = ast.MemberExpression(expression, property_name)
                continue
            if self._match("("):
                arguments = []
                if not self._at(")"):
                    while True:
                        arguments.append(self._expression())
                        if not self._match(","):
                            break
                self._expect(")")
                expression = ast.CallExpression(expression, arguments)
                continue
            break
        return expression


    def _brace_literal(self):
        """Parse an object literal or a collection of brace-delimited values."""
        self._expect("{")

        if self._match("}"):
            return ast.ObjectLiteral([])

        following = self.tokens[self.position + 1]
        is_object = (
            self._current().kind in ("IDENTIFIER", "KEYWORD")
            and following.value == ":"
        )

        if is_object:
            fields = []
            while True:
                key = self._current()
                if key.kind not in ("IDENTIFIER", "KEYWORD"):
                    raise ParserError(
                        f"Expected object field name, got {key.value!r} "
                        f"at {key.line}:{key.column}"
                    )
                self._advance()
                self._expect(":")
                fields.append((key.value, self._expression()))

                if self._match(","):
                    if self._at("}"):
                        break
                    continue
                if self._at("}"):
                    break

                current = self._current()
                next_token = self.tokens[self.position + 1]
                if (current.kind in ("IDENTIFIER", "KEYWORD")
                        and next_token.value == ":"):
                    continue
                raise ParserError(
                    f"Expected ',' or '}}' after object field, got "
                    f"{current.value!r} at {current.line}:{current.column}"
                )

            self._expect("}")
            return ast.ObjectLiteral(fields)

        elements = []
        while True:
            elements.append(self._expression())
            if self._match(","):
                if self._at("}"):
                    break
                continue
            if self._at("}"):
                break
            if self._at("{"):
                continue
            current = self._current()
            raise ParserError(
                f"Expected ',' or '}}' after collection element, got "
                f"{current.value!r} at {current.line}:{current.column}"
            )

        self._expect("}")
        return ast.CollectionLiteral(elements)

    def _looks_like_arrow_function(self):
        if not self._at("("):
            return False
        depth = 0
        for index in range(self.position, len(self.tokens)):
            value = self.tokens[index].value
            if value == "(":
                depth += 1
            elif value == ")":
                depth -= 1
                if depth == 0:
                    return (
                        index + 1 < len(self.tokens)
                        and self.tokens[index + 1].value == "=>"
                    )
        return False

    def _arrow_function(self):
        self._expect("(")
        parameters = []
        if not self._at(")"):
            while True:
                parameters.append(
                    self._expect_kind("IDENTIFIER", "callback parameter").value
                )
                if not self._match(","):
                    break
        self._expect(")")
        self._expect("=>")
        body = self._block()
        return ast.ArrowFunctionExpression(parameters, body)

    def _primary(self):
        token = self._current()
        if self._match("lambda"):
            parameters = []
            if self._match("("):
                if not self._at(")"):
                    while True:
                        parameters.append(self._expect_kind("IDENTIFIER", "lambda parameter").value)
                        if not self._match(","):
                            break
                self._expect(")")
            else:
                parameters.append(self._expect_kind("IDENTIFIER", "lambda parameter").value)
            self._expect("=>")
            body = self._block() if self._at("{") else self._expression()
            return ast.LambdaFunctionExpression(parameters, body)
        if self._match("new"):
            class_token = self._expect_kind("IDENTIFIER", "class name after 'new'")
            callee = ast.Identifier(class_token.value)
            arguments = []
            if self._match("("):
                if not self._at(")"):
                    while True:
                        arguments.append(self._expression())
                        if not self._match(","):
                            break
                self._expect(")")
            return ast.NewExpression(callee, arguments)
        if token.kind == "NUMBER":
            self._advance()
            raw = token.value.replace("_", "")
            value = float(raw) if "." in raw else int(raw)
            return ast.Literal(value, token.value)
        if token.kind == "STRING":
            self._advance()
            return ast.Literal(token.value, token.value)
        if token.kind == "IDENTIFIER" and token.value in ("true", "false", "null", "undefined"):
            self._advance()
            values = {
                "true": True,
                "false": False,
                "null": None,
                "undefined": None,
            }
            return ast.Literal(values[token.value], token.value)
        if token.kind == "KEYWORD" and token.value == "match":
            self._advance()
            return ast.Identifier(token.value)
        if token.kind in ("IDENTIFIER", "KEYWORD") and token.value == "Array":
            self._advance()
            return ast.Identifier(token.value)
        if token.kind == "IDENTIFIER":
            self._advance()
            return ast.Identifier(token.value)
        if self._at("{"):
            return self._brace_literal()
        if self._looks_like_arrow_function():
            return self._arrow_function()
        if self._match("("):
            expression = self._expression()
            self._expect(")")
            return expression
        raise ParserError(
            f"Expected an expression, got {token.value!r} "
            f"at {token.line}:{token.column}"
        )


def parse(source_or_tokens):
    """Parse source text or an already-tokenized list into a Program AST."""
    tokens = tokenize(source_or_tokens) if isinstance(source_or_tokens, str) else source_or_tokens
    return Parser(tokens).parse()
