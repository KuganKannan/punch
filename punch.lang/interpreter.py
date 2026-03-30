import math as py_math
import os
import random
import re
import subprocess
import time as py_time
from dataclasses import dataclass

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


class PunchRuntimeError(Exception):
    def __init__(self, message, line=None, suggestion=None):
        self.message = message
        self.line = line
        self.suggestion = suggestion
        super().__init__(self.__str__())

    def __str__(self):
        location = f" (line {self.line})" if self.line else ""
        text = f"❌ Runtime Error{location}\n   {self.message}"
        if self.suggestion:
            text += f"\n   Fix: {self.suggestion}"
        return text


class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


class Environment:
    def __init__(self, parent=None):
        self.parent = parent
        self.values = {}

    def define(self, name, value):
        self.values[name] = value
        return value

    def assign(self, name, value):
        if name in self.values:
            self.values[name] = value
            return value
        if self.parent is not None:
            return self.parent.assign(name, value)
        raise PunchRuntimeError(
            f"Undefined variable '{name}'.",
            suggestion=f"Declare it first with: let {name} = ...",
        )

    def get(self, name):
        if name in self.values:
            return self.values[name]
        if self.parent is not None:
            return self.parent.get(name)
        raise PunchRuntimeError(
            f"Undefined variable '{name}'.",
            suggestion=f"Check the spelling or declare '{name}' before using it.",
        )

    def snapshot(self):
        data = {}
        if self.parent is not None:
            data.update(self.parent.snapshot())
        data.update(self.values)
        return data


@dataclass
class ModuleObject:
    name: str
    values: dict

    def __getattr__(self, item):
        if item in self.values:
            return self.values[item]
        raise AttributeError(item)


@dataclass
class HttpResponse:
    status: int
    text: str
    headers: dict
    json: object = None


class PunchFunction:
    def __init__(self, name, parameters, body, closure, interpreter):
        self.name = name
        self.parameters = parameters
        self.body = body
        self.closure = closure
        self.interpreter = interpreter

    def bind(self, instance):
        scope = Environment(self.closure)
        scope.define("self", instance)
        return PunchFunction(self.name, self.parameters, self.body, scope, self.interpreter)

    def __call__(self, *arguments):
        if len(arguments) != len(self.parameters):
            raise PunchRuntimeError(
                f"Function '{self.name}' expected {len(self.parameters)} arguments but got {len(arguments)}.",
                suggestion="Check the function call and the parameter list.",
            )

        scope = Environment(self.closure)
        for name, value in zip(self.parameters, arguments):
            scope.define(name, value)

        try:
            self.interpreter.execute_block(self.body.statements, scope)
        except ReturnSignal as signal:
            return signal.value
        return None


class PunchClass:
    def __init__(self, name, methods):
        self.name = name
        self.methods = methods

    def find_method(self, name):
        return self.methods.get(name)

    def __call__(self, *arguments):
        instance = PunchInstance(self)
        initializer = self.find_method("init")
        if initializer:
            initializer.bind(instance)(*arguments)
        elif arguments:
            raise PunchRuntimeError(
                f"Class '{self.name}' does not define init(...) but arguments were provided.",
                suggestion="Add func init(...) to the class or remove the extra arguments.",
            )
        return instance


class PunchInstance:
    def __init__(self, klass):
        self.klass = klass
        self.fields = {}

    def get(self, name):
        if name in self.fields:
            return self.fields[name]
        method = self.klass.find_method(name)
        if method:
            return method.bind(self)
        raise PunchRuntimeError(
            f"Object of class '{self.klass.name}' has no property '{name}'.",
            suggestion="Check the member name or define it in the class.",
        )

    def set(self, name, value):
        self.fields[name] = value
        return value


class Interpreter:
    def __init__(self, output_handler=None, status_handler=None, module_search_paths=None, current_dir=None, module_cache=None):
        self.output_handler = output_handler or self._default_output
        self.status_handler = status_handler or (lambda _message: None)
        self.current_dir = current_dir or os.getcwd()
        self.module_search_paths = module_search_paths or [self.current_dir]
        self.module_cache = module_cache if module_cache is not None else {}
        self.globals = Environment()
        self.environment = self.globals
        self._register_builtins()

    def _default_output(self, message, kind="info"):
        print(message)

    def _register_builtins(self):
        self.globals.define("print", lambda *values: self._builtin_print(*values))
        self.globals.define("len", len)
        self.globals.define("range", self._builtin_range)
        self.globals.define("type", lambda value: type(value).__name__)
        self.globals.define("str", lambda value: str(value))
        self.globals.define("int", lambda value: int(value))
        self.globals.define("float", lambda value: float(value))
        self.globals.define("bool", lambda value: bool(value))
        self.globals.define("list", lambda value: list(value))
        self.globals.define("dict", lambda value: dict(value))
        self.globals.define("math", ModuleObject("math", {
            "sqrt": lambda value: py_math.sqrt(value),
            "pow": lambda left, right: py_math.pow(left, right),
            "random": lambda: random.random(),
        }))
        self.globals.define("time", ModuleObject("time", {
            "sleep": lambda seconds: py_time.sleep(seconds),
            "timestamp": lambda: py_time.time(),
        }))
        self.globals.define("file", ModuleObject("file", {
            "read": self._file_read,
            "write": self._file_write,
        }))
        self.globals.define("system", ModuleObject("system", {
            "run": self._system_run,
        }))
        self.globals.define("http", ModuleObject("http", {
            "get": self._http_get,
            "post": self._http_post,
        }))

    def _builtin_print(self, *values):
        text = " ".join(self._stringify(value) for value in values)
        self.output_handler(text, "info")
        return text

    def _builtin_range(self, *args):
        return list(range(*args))

    def _file_read(self, path):
        file_path = self._resolve_path(path)
        with open(file_path, "r", encoding="utf-8") as handle:
            return handle.read()

    def _file_write(self, path, content):
        file_path = self._resolve_path(path)
        with open(file_path, "w", encoding="utf-8") as handle:
            handle.write(str(content))
        return file_path

    def _system_run(self, command):
        completed = subprocess.run(command, shell=True, capture_output=True, text=True)
        return {
            "code": completed.returncode,
            "stdout": completed.stdout.strip(),
            "stderr": completed.stderr.strip(),
        }

    def _http_get(self, url, headers=None):
        return self._http_request("get", url, headers=headers)

    def _http_post(self, url, data=None, headers=None):
        return self._http_request("post", url, data=data, headers=headers)

    def _http_request(self, method, url, data=None, headers=None):
        try:
            import requests
        except ImportError as error:
            raise PunchRuntimeError(
                "HTTP support requires the 'requests' package.",
                suggestion="Install requests in the Python environment running Punch.",
            ) from error

        try:
            response = requests.request(method, url, json=data, headers=headers, timeout=10)
            json_data = None
            try:
                json_data = response.json()
            except ValueError:
                json_data = None
            return HttpResponse(response.status_code, response.text, dict(response.headers), json=json_data)
        except requests.RequestException as error:
            raise PunchRuntimeError(
                f"HTTP {method.upper()} failed: {error}",
                suggestion="Check the URL, network access, or request headers.",
            ) from error

    def _resolve_path(self, path):
        if os.path.isabs(path):
            return path
        return os.path.join(self.current_dir, path)

    def _stringify(self, value):
        if isinstance(value, ModuleObject):
            return f"<module {value.name}>"
        if isinstance(value, PunchClass):
            return f"<class {value.name}>"
        if isinstance(value, PunchInstance):
            return f"<instance {value.klass.name}>"
        return str(value)

    def run(self, statements):
        result = None
        for statement in statements:
            result = self.visit(statement)
        return result

    def execute_block(self, statements, environment):
        previous = self.environment
        self.environment = environment
        try:
            result = None
            for statement in statements:
                result = self.visit(statement)
            return result
        finally:
            self.environment = previous

    def visit(self, node):
        method_name = f"visit_{node.__class__.__name__}"
        method = getattr(self, method_name, None)
        if method is None:
            raise PunchRuntimeError(f"No interpreter handler for {node.__class__.__name__}.")
        return method(node)

    def visit_Number(self, node):
        return node.value

    def visit_String(self, node):
        return self._interpolate(node.value)

    def visit_Boolean(self, node):
        return node.value

    def visit_Null(self, node):
        return None

    def visit_Identifier(self, node):
        try:
            return self.environment.get(node.name)
        except PunchRuntimeError as error:
            error.line = error.line or node.line
            raise error

    def visit_Array(self, node):
        return [self.visit(element) for element in node.elements]

    def visit_Dictionary(self, node):
        return {self.visit(key): self.visit(value) for key, value in node.pairs}

    def visit_UnaryOperation(self, node):
        value = self.visit(node.operand)
        if node.operator == "-":
            return -value
        if node.operator == "not":
            return not self._is_truthy(value)
        raise PunchRuntimeError(f"Unsupported unary operator '{node.operator}'.", line=node.line)

    def visit_BinaryOperation(self, node):
        if node.operator == "and":
            left = self.visit(node.left)
            if not self._is_truthy(left):
                return left
            return self.visit(node.right)
        if node.operator == "or":
            left = self.visit(node.left)
            if self._is_truthy(left):
                return left
            return self.visit(node.right)

        left = self.visit(node.left)
        right = self.visit(node.right)

        operations = {
            "+": lambda: left + right,
            "-": lambda: left - right,
            "*": lambda: left * right,
            "/": lambda: left / right,
            "%": lambda: left % right,
            "**": lambda: left ** right,
            "==": lambda: left == right,
            "!=": lambda: left != right,
            ">": lambda: left > right,
            ">=": lambda: left >= right,
            "<": lambda: left < right,
            "<=": lambda: left <= right,
        }

        if node.operator not in operations:
            raise PunchRuntimeError(f"Unsupported operator '{node.operator}'.", line=node.line)

        try:
            return operations[node.operator]()
        except Exception as error:
            raise PunchRuntimeError(str(error), line=node.line) from error

    def visit_AttributeAccess(self, node):
        target = self.visit(node.target)
        name = node.name

        if isinstance(target, PunchInstance):
            return target.get(name)
        if isinstance(target, ModuleObject):
            return getattr(target, name)
        if isinstance(target, HttpResponse) and hasattr(target, name):
            return getattr(target, name)
        if isinstance(target, dict) and name in target:
            return target[name]
        if hasattr(target, name):
            return getattr(target, name)

        raise PunchRuntimeError(
            f"Property '{name}' does not exist on this value.",
            line=node.line,
            suggestion="Check the property name or convert the value before accessing it.",
        )

    def visit_IndexAccess(self, node):
        target = self.visit(node.target)
        index = self.visit(node.index)
        try:
            return target[index]
        except Exception as error:
            raise PunchRuntimeError(str(error), line=node.line) from error

    def visit_CallExpression(self, node):
        callee = self.visit(node.callee)
        arguments = [self.visit(argument) for argument in node.arguments]

        try:
            return callee(*arguments)
        except PunchRuntimeError:
            raise
        except TypeError as error:
            raise PunchRuntimeError(str(error), line=node.line) from error
        except Exception as error:
            raise PunchRuntimeError(str(error), line=node.line) from error

    def visit_ExpressionStatement(self, node):
        return self.visit(node.expression)

    def visit_Assignment(self, node):
        value = self.visit(node.value)
        return self._assign_target(node.target, value, node.line)

    def visit_LetStatement(self, node):
        value = self.visit(node.value)
        self.environment.define(node.name, value)
        return value

    def visit_PrintStatement(self, node):
        value = self.visit(node.value)
        self.output_handler(self._stringify(value), "info")
        return value

    def visit_Block(self, node):
        scope = Environment(self.environment)
        return self.execute_block(node.statements, scope)

    def visit_IfStatement(self, node):
        if self._is_truthy(self.visit(node.condition)):
            return self.visit_Block(node.body)

        for condition, body in node.elif_blocks:
            if self._is_truthy(self.visit(condition)):
                return self.visit_Block(body)

        if node.else_body is not None:
            return self.visit_Block(node.else_body)
        return None

    def visit_WhileLoop(self, node):
        result = None
        while self._is_truthy(self.visit(node.condition)):
            result = self.visit_Block(node.body)
        return result

    def visit_ForLoop(self, node):
        iterable = self.visit(node.iterable)
        result = None
        for value in iterable:
            scope = Environment(self.environment)
            scope.define(node.var_name, value)
            result = self.execute_block(node.body.statements, scope)
        return result

    def visit_FunctionDefinition(self, node):
        function = PunchFunction(node.name, node.parameters, node.body, self.environment, self)
        self.environment.define(node.name, function)
        return function

    def visit_ReturnStatement(self, node):
        value = self.visit(node.value) if node.value is not None else None
        raise ReturnSignal(value)

    def visit_ClassDefinition(self, node):
        methods = {}
        for method in node.methods:
            methods[method.name] = PunchFunction(method.name, method.parameters, method.body, self.environment, self)
        klass = PunchClass(node.name, methods)
        self.environment.define(node.name, klass)
        return klass

    def visit_TryCatchStatement(self, node):
        try:
            return self.visit_Block(node.try_block)
        except PunchRuntimeError as error:
            scope = Environment(self.environment)
            if node.error_name:
                scope.define(node.error_name, str(error))
            return self.execute_block(node.catch_block.statements, scope)

    def visit_ImportStatement(self, node):
        module = self._load_module(node.module_name)
        self.environment.define(node.module_name, module)
        return module

    def _assign_target(self, target, value, line):
        if isinstance(target, Identifier):
            self.environment.assign(target.name, value)
            return value
        if isinstance(target, AttributeAccess):
            obj = self.visit(target.target)
            if isinstance(obj, PunchInstance):
                return obj.set(target.name, value)
            if isinstance(obj, dict):
                obj[target.name] = value
                return value
            setattr(obj, target.name, value)
            return value
        if isinstance(target, IndexAccess):
            obj = self.visit(target.target)
            index = self.visit(target.index)
            obj[index] = value
            return value
        raise PunchRuntimeError("Invalid assignment target.", line=line)

    def _is_truthy(self, value):
        return bool(value)

    def _interpolate(self, text):
        pattern = re.compile(r"\$\{([^}]+)\}")

        def replace(match):
            expression = match.group(1)
            value = self._evaluate_inline_expression(expression)
            return self._stringify(value)

        return pattern.sub(replace, text)

    def _evaluate_inline_expression(self, expression):
        from lexer import Lexer
        from parser import Parser

        tokens = Lexer(expression).tokenize()
        parser = Parser(tokens)
        expr = parser.expression()
        return self.visit(expr)

    def _load_module(self, module_name):
        if module_name in self.module_cache:
            return self.module_cache[module_name]

        try:
            return self.globals.get(module_name)
        except PunchRuntimeError:
            pass

        candidate_paths = []
        for base_path in [self.current_dir, *self.module_search_paths]:
            candidate_paths.append(os.path.join(base_path, f"{module_name}.punch"))

        module_path = next((path for path in candidate_paths if os.path.exists(path)), None)
        if module_path is None:
            raise PunchRuntimeError(
                f"Module '{module_name}' was not found.",
                suggestion=f"Create {module_name}.punch or import one of the built-in modules.",
            )

        from lexer import Lexer
        from parser import Parser

        with open(module_path, "r", encoding="utf-8") as handle:
            source = handle.read()

        lexer = Lexer(source)
        parser = Parser(lexer.tokenize())
        statements = parser.parse()

        module_interpreter = Interpreter(
            output_handler=self.output_handler,
            status_handler=self.status_handler,
            module_search_paths=[os.path.dirname(module_path), *self.module_search_paths],
            current_dir=os.path.dirname(module_path),
            module_cache=self.module_cache,
        )
        module_interpreter.run(statements)
        module = ModuleObject(module_name, module_interpreter.environment.snapshot())
        self.module_cache[module_name] = module
        return module
