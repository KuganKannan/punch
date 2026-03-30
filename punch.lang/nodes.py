from dataclasses import dataclass, field
from typing import Any, List, Optional, Tuple


@dataclass
class Number:
    value: Any
    line: int = 0


@dataclass
class String:
    value: str
    line: int = 0


@dataclass
class Boolean:
    value: bool
    line: int = 0


@dataclass
class Null:
    line: int = 0


@dataclass
class Identifier:
    name: str
    line: int = 0


@dataclass
class Array:
    elements: List[Any]
    line: int = 0


@dataclass
class Dictionary:
    pairs: List[Tuple[Any, Any]]
    line: int = 0


@dataclass
class UnaryOperation:
    operator: str
    operand: Any
    line: int = 0


@dataclass
class BinaryOperation:
    left: Any
    operator: str
    right: Any
    line: int = 0


@dataclass
class AttributeAccess:
    target: Any
    name: str
    line: int = 0


@dataclass
class IndexAccess:
    target: Any
    index: Any
    line: int = 0


@dataclass
class CallExpression:
    callee: Any
    arguments: List[Any]
    line: int = 0


@dataclass
class ExpressionStatement:
    expression: Any
    line: int = 0


@dataclass
class Assignment:
    target: Any
    value: Any
    declare: bool = False
    line: int = 0


@dataclass
class LetStatement:
    name: str
    value: Any
    line: int = 0


@dataclass
class PrintStatement:
    value: Any
    line: int = 0


@dataclass
class Block:
    statements: List[Any] = field(default_factory=list)
    line: int = 0


@dataclass
class IfStatement:
    condition: Any
    body: Block
    elif_blocks: List[Tuple[Any, Block]] = field(default_factory=list)
    else_body: Optional[Block] = None
    line: int = 0


@dataclass
class WhileLoop:
    condition: Any
    body: Block
    line: int = 0


@dataclass
class ForLoop:
    var_name: str
    iterable: Any
    body: Block
    line: int = 0


@dataclass
class FunctionDefinition:
    name: str
    parameters: List[str]
    body: Block
    line: int = 0


@dataclass
class ReturnStatement:
    value: Optional[Any]
    line: int = 0


@dataclass
class ClassDefinition:
    name: str
    methods: List[FunctionDefinition]
    line: int = 0


@dataclass
class TryCatchStatement:
    try_block: Block
    error_name: Optional[str]
    catch_block: Block
    line: int = 0


@dataclass
class ImportStatement:
    module_name: str
    line: int = 0
