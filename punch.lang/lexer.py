from dataclasses import dataclass


class PunchSyntaxError(Exception):
    def __init__(self, message, line, column, suggestion=None):
        self.message = message
        self.line = line
        self.column = column
        self.suggestion = suggestion
        super().__init__(self.__str__())

    def __str__(self):
        text = f"❌ Syntax Error (line {self.line}, col {self.column})\n   {self.message}"
        if self.suggestion:
            text += f"\n   Fix: {self.suggestion}"
        return text


@dataclass(frozen=True)
class Token:
    type: str
    value: object
    line: int
    column: int


class Lexer:
    KEYWORDS = {
        "let": "LET",
        "print": "PRINT",
        "if": "IF",
        "elif": "ELIF",
        "else": "ELSE",
        "while": "WHILE",
        "for": "FOR",
        "in": "IN",
        "func": "FUNC",
        "return": "RETURN",
        "class": "CLASS",
        "try": "TRY",
        "catch": "CATCH",
        "import": "IMPORT",
        "and": "AND",
        "or": "OR",
        "not": "NOT",
        "true": "TRUE",
        "false": "FALSE",
        "null": "NULL",
    }

    SINGLE_CHAR_TOKENS = {
        "(": "LPAREN",
        ")": "RPAREN",
        "{": "LBRACE",
        "}": "RBRACE",
        "[": "LBRACKET",
        "]": "RBRACKET",
        ",": "COMMA",
        ".": "DOT",
        ":": "COLON",
        ";": "SEMICOLON",
        "+": "PLUS",
        "-": "MINUS",
        "*": "STAR",
        "/": "SLASH",
        "%": "PERCENT",
        "=": "EQUAL",
        ">": "GREATER",
        "<": "LESS",
    }

    DOUBLE_CHAR_TOKENS = {
        "==": "EQUAL_EQUAL",
        "!=": "BANG_EQUAL",
        ">=": "GREATER_EQUAL",
        "<=": "LESS_EQUAL",
        "**": "POWER",
    }

    def __init__(self, text):
        self.text = text
        self.position = 0
        self.line = 1
        self.column = 1

    def current(self):
        if self.position >= len(self.text):
            return None
        return self.text[self.position]

    def peek(self, offset=1):
        index = self.position + offset
        if index >= len(self.text):
            return None
        return self.text[index]

    def advance(self):
        char = self.current()
        self.position += 1
        if char == "\n":
            self.line += 1
            self.column = 1
        else:
            self.column += 1
        return char

    def make_token(self, type_name, value, line, column):
        return Token(type_name, value, line, column)

    def error(self, message, suggestion=None):
        raise PunchSyntaxError(message, self.line, self.column, suggestion)

    def skip_comment(self):
        while self.current() is not None and self.current() != "\n":
            self.advance()

    def read_number(self):
        line = self.line
        column = self.column
        number = []
        has_dot = False

        while self.current() is not None:
            char = self.current()
            if char == "." and not has_dot and self.peek() and self.peek().isdigit():
                has_dot = True
                number.append(self.advance())
                continue
            if not char.isdigit():
                break
            number.append(self.advance())

        value = "".join(number)
        if has_dot:
            return self.make_token("NUMBER", float(value), line, column)
        return self.make_token("NUMBER", int(value), line, column)

    def read_identifier(self):
        line = self.line
        column = self.column
        identifier = []

        while self.current() is not None and (self.current().isalnum() or self.current() == "_"):
            identifier.append(self.advance())

        value = "".join(identifier)
        token_type = self.KEYWORDS.get(value, "IDENTIFIER")
        return self.make_token(token_type, value, line, column)

    def read_string(self):
        quote = self.advance()
        line = self.line
        column = self.column - 1
        chars = []
        escape_map = {
            "n": "\n",
            "t": "\t",
            "r": "\r",
            '"': '"',
            "'": "'",
            "\\": "\\",
        }

        while self.current() is not None and self.current() != quote:
            if self.current() == "\\":
                self.advance()
                escaped = self.current()
                if escaped is None:
                    self.error("Unterminated string literal", "Close the string with a matching quote.")
                chars.append(escape_map.get(escaped, escaped))
                self.advance()
                continue
            chars.append(self.advance())

        if self.current() != quote:
            raise PunchSyntaxError(
                "Unterminated string literal",
                line,
                column,
                "Close the string with a matching quote.",
            )

        self.advance()
        return self.make_token("STRING", "".join(chars), line, column)

    def tokenize(self):
        tokens = []

        while self.current() is not None:
            char = self.current()

            if char.isspace():
                self.advance()
                continue

            if char == "#":
                self.skip_comment()
                continue

            if char == "/" and self.peek() == "/":
                self.skip_comment()
                continue

            if char.isdigit():
                tokens.append(self.read_number())
                continue

            if char.isalpha() or char == "_":
                tokens.append(self.read_identifier())
                continue

            if char in {'"', "'"}:
                tokens.append(self.read_string())
                continue

            pair = f"{char}{self.peek() or ''}"
            if pair in self.DOUBLE_CHAR_TOKENS:
                tokens.append(self.make_token(self.DOUBLE_CHAR_TOKENS[pair], pair, self.line, self.column))
                self.advance()
                self.advance()
                continue

            if char in self.SINGLE_CHAR_TOKENS:
                tokens.append(self.make_token(self.SINGLE_CHAR_TOKENS[char], char, self.line, self.column))
                self.advance()
                continue

            self.error(f"Unexpected character '{char}'", "Remove it or replace it with valid Punch syntax.")

        tokens.append(self.make_token("EOF", None, self.line, self.column))
        return tokens
