from lexer import PunchSyntaxError
from nodes import (
    Array,
    Assignment,
    AttributeAccess,
    BinaryOperation,
    Block,
    Boolean,
    CallExpression,
    ClassDefinition,
    Dictionary,
    ExpressionStatement,
    ForLoop,
    FunctionDefinition,
    Identifier,
    IfStatement,
    ImportStatement,
    IndexAccess,
    LetStatement,
    Null,
    Number,
    PrintStatement,
    ReturnStatement,
    String,
    TryCatchStatement,
    UnaryOperation,
    WhileLoop,
)


class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0

    def current(self):
        return self.tokens[self.pos]

    def previous(self):
        return self.tokens[self.pos - 1]

    def is_at_end(self):
        return self.current().type == "EOF"

    def advance(self):
        if not self.is_at_end():
            self.pos += 1
        return self.previous()

    def check(self, *types):
        if self.is_at_end():
            return False
        return self.current().type in types

    def match(self, *types):
        if self.check(*types):
            return self.advance()
        return None

    def expect(self, token_type, message, suggestion=None):
        if self.check(token_type):
            return self.advance()
        token = self.current()
        raise PunchSyntaxError(message, token.line, token.column, suggestion)

    def consume_statement_end(self):
        while self.match("SEMICOLON"):
            pass

    def parse(self):
        statements = []
        while not self.is_at_end():
            if self.match("SEMICOLON"):
                continue
            statements.append(self.statement())
        return statements

    def statement(self):
        token = self.current()

        if token.type == "IMPORT":
            return self.import_statement()
        if token.type == "LET":
            return self.let_statement()
        if token.type == "PRINT":
            return self.print_statement()
        if token.type == "IF":
            return self.if_statement()
        if token.type == "WHILE":
            return self.while_statement()
        if token.type == "FOR":
            return self.for_statement()
        if token.type == "FUNC":
            return self.function_definition()
        if token.type == "RETURN":
            return self.return_statement()
        if token.type == "CLASS":
            return self.class_definition()
        if token.type == "TRY":
            return self.try_catch_statement()

        statement = self.expression_statement()
        self.consume_statement_end()
        return statement

    def import_statement(self):
        keyword = self.advance()
        module_token = self.expect(
            "IDENTIFIER",
            "Expected a module name after 'import'.",
            "Use file-based imports like: import utils",
        )
        self.consume_statement_end()
        return ImportStatement(module_token.value, line=keyword.line)

    def let_statement(self):
        keyword = self.advance()
        name = self.expect(
            "IDENTIFIER",
            "Expected a variable name after 'let'.",
            "Write assignments like: let score = 42",
        )
        self.expect("EQUAL", "Expected '=' after the variable name.", "Use: let name = value")
        value = self.expression()
        self.consume_statement_end()
        return LetStatement(name.value, value, line=keyword.line)

    def print_statement(self):
        keyword = self.advance()
        if self.match("LPAREN"):
            value = self.expression()
            self.expect("RPAREN", "Expected ')' after print value.", "Close the print call with ')'.")
        else:
            value = self.expression()
        self.consume_statement_end()
        return PrintStatement(value, line=keyword.line)

    def if_statement(self):
        keyword = self.advance()
        condition = self.expression()
        body = self.block()
        elif_blocks = []

        while self.match("ELIF"):
            elif_condition = self.expression()
            elif_blocks.append((elif_condition, self.block()))

        else_body = None
        if self.match("ELSE"):
            else_body = self.block()

        return IfStatement(condition, body, elif_blocks, else_body, line=keyword.line)

    def while_statement(self):
        keyword = self.advance()
        condition = self.expression()
        body = self.block()
        return WhileLoop(condition, body, line=keyword.line)

    def for_statement(self):
        keyword = self.advance()
        name = self.expect(
            "IDENTIFIER",
            "Expected a loop variable after 'for'.",
            "Use loops like: for item in items { ... }",
        )
        self.expect("IN", "Expected 'in' inside the for loop.", "Use: for item in items { ... }")
        iterable = self.expression()
        body = self.block()
        return ForLoop(name.value, iterable, body, line=keyword.line)

    def function_definition(self):
        keyword = self.advance()
        name = self.expect(
            "IDENTIFIER",
            "Expected a function name after 'func'.",
            "Use definitions like: func greet(name) { ... }",
        )
        self.expect("LPAREN", "Expected '(' after the function name.")
        parameters = []
        if not self.check("RPAREN"):
            while True:
                parameter = self.expect("IDENTIFIER", "Expected a parameter name.")
                parameters.append(parameter.value)
                if not self.match("COMMA"):
                    break
        self.expect("RPAREN", "Expected ')' after function parameters.")
        body = self.block()
        return FunctionDefinition(name.value, parameters, body, line=keyword.line)

    def return_statement(self):
        keyword = self.advance()
        value = None
        if not self.check("SEMICOLON", "RBRACE", "EOF"):
            value = self.expression()
        self.consume_statement_end()
        return ReturnStatement(value, line=keyword.line)

    def class_definition(self):
        keyword = self.advance()
        name = self.expect(
            "IDENTIFIER",
            "Expected a class name after 'class'.",
            "Use: class User { func init(name) { ... } }",
        )
        self.expect("LBRACE", "Expected '{' to start the class body.")
        methods = []
        while not self.check("RBRACE") and not self.is_at_end():
            if self.match("SEMICOLON"):
                continue
            if not self.check("FUNC"):
                token = self.current()
                raise PunchSyntaxError(
                    "Only methods are allowed inside a class body.",
                    token.line,
                    token.column,
                    "Define methods with 'func methodName(...) { ... }'.",
                )
            methods.append(self.function_definition())
        self.expect("RBRACE", "Expected '}' after the class body.")
        return ClassDefinition(name.value, methods, line=keyword.line)

    def try_catch_statement(self):
        keyword = self.advance()
        try_block = self.block()
        self.expect("CATCH", "Expected 'catch' after the try block.", "Use: try { ... } catch(err) { ... }")
        error_name = None
        if self.match("LPAREN"):
            name = self.expect("IDENTIFIER", "Expected an error variable inside catch(...).")
            error_name = name.value
            self.expect("RPAREN", "Expected ')' after catch variable.")
        elif self.check("IDENTIFIER"):
            error_name = self.advance().value
        catch_block = self.block()
        return TryCatchStatement(try_block, error_name, catch_block, line=keyword.line)

    def block(self):
        start = self.expect("LBRACE", "Expected '{' to start a block.", "Punch uses braces for blocks: if condition { ... }")
        statements = []
        while not self.check("RBRACE") and not self.is_at_end():
            if self.match("SEMICOLON"):
                continue
            statements.append(self.statement())
        self.expect("RBRACE", "Expected '}' to close the block.", "Add a closing brace for this block.")
        return Block(statements, line=start.line)

    def expression_statement(self):
        expr = self.expression()
        if self.match("EQUAL"):
            if not isinstance(expr, (Identifier, AttributeAccess, IndexAccess)):
                token = self.previous()
                raise PunchSyntaxError(
                    "Invalid assignment target.",
                    token.line,
                    token.column,
                    "Assign to a variable, object property, or list item.",
                )
            value = self.expression()
            return Assignment(expr, value, False, line=token.line)
        return ExpressionStatement(expr, line=getattr(expr, "line", 0))

    def expression(self):
        return self.logical_or()

    def logical_or(self):
        expr = self.logical_and()
        while self.match("OR"):
            operator = self.previous()
            right = self.logical_and()
            expr = BinaryOperation(expr, operator.value, right, line=operator.line)
        return expr

    def logical_and(self):
        expr = self.equality()
        while self.match("AND"):
            operator = self.previous()
            right = self.equality()
            expr = BinaryOperation(expr, operator.value, right, line=operator.line)
        return expr

    def equality(self):
        expr = self.comparison()
        while self.match("EQUAL_EQUAL", "BANG_EQUAL"):
            operator = self.previous()
            right = self.comparison()
            expr = BinaryOperation(expr, operator.value, right, line=operator.line)
        return expr

    def comparison(self):
        expr = self.term()
        while self.match("GREATER", "GREATER_EQUAL", "LESS", "LESS_EQUAL"):
            operator = self.previous()
            right = self.term()
            expr = BinaryOperation(expr, operator.value, right, line=operator.line)
        return expr

    def term(self):
        expr = self.factor()
        while self.match("PLUS", "MINUS"):
            operator = self.previous()
            right = self.factor()
            expr = BinaryOperation(expr, operator.value, right, line=operator.line)
        return expr

    def factor(self):
        expr = self.power()
        while self.match("STAR", "SLASH", "PERCENT"):
            operator = self.previous()
            right = self.power()
            expr = BinaryOperation(expr, operator.value, right, line=operator.line)
        return expr

    def power(self):
        expr = self.unary()
        if self.match("POWER"):
            operator = self.previous()
            right = self.power()
            expr = BinaryOperation(expr, operator.value, right, line=operator.line)
        return expr

    def unary(self):
        if self.match("NOT", "MINUS"):
            operator = self.previous()
            operand = self.unary()
            return UnaryOperation(operator.value, operand, line=operator.line)
        return self.call()

    def call(self):
        expr = self.primary()

        while True:
            if self.match("LPAREN"):
                arguments = []
                if not self.check("RPAREN"):
                    while True:
                        arguments.append(self.expression())
                        if not self.match("COMMA"):
                            break
                closing = self.expect("RPAREN", "Expected ')' after function arguments.")
                expr = CallExpression(expr, arguments, line=closing.line)
                continue

            if self.match("DOT"):
                name = self.expect(
                    "IDENTIFIER",
                    "Expected a property name after '.'.",
                    "Access members like object.name",
                )
                expr = AttributeAccess(expr, name.value, line=name.line)
                continue

            if self.match("LBRACKET"):
                index = self.expression()
                closing = self.expect("RBRACKET", "Expected ']' after the index expression.")
                expr = IndexAccess(expr, index, line=closing.line)
                continue

            break

        return expr

    def primary(self):
        token = self.current()

        if self.match("NUMBER"):
            return Number(token.value, line=token.line)
        if self.match("STRING"):
            return String(token.value, line=token.line)
        if self.match("TRUE"):
            return Boolean(True, line=token.line)
        if self.match("FALSE"):
            return Boolean(False, line=token.line)
        if self.match("NULL"):
            return Null(line=token.line)
        if self.match("IDENTIFIER"):
            return Identifier(token.value, line=token.line)
        if self.match("LPAREN"):
            expr = self.expression()
            self.expect("RPAREN", "Expected ')' after the grouped expression.")
            return expr
        if self.match("LBRACKET"):
            elements = []
            if not self.check("RBRACKET"):
                while True:
                    elements.append(self.expression())
                    if not self.match("COMMA"):
                        break
            self.expect("RBRACKET", "Expected ']' after the list literal.")
            return Array(elements, line=token.line)
        if self.match("LBRACE"):
            pairs = []
            if not self.check("RBRACE"):
                while True:
                    key = self.expression()
                    self.expect("COLON", "Expected ':' between dictionary key and value.")
                    value = self.expression()
                    pairs.append((key, value))
                    if not self.match("COMMA"):
                        break
            self.expect("RBRACE", "Expected '}' after the dictionary literal.")
            return Dictionary(pairs, line=token.line)

        raise PunchSyntaxError(
            f"Unexpected token '{token.value}'.",
            token.line,
            token.column,
            "Start with a value, variable name, function call, or block-aware statement.",
        )
