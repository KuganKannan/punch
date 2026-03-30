from lexer import Lexer
from parser import Parser
from interpreter import Interpreter

code = """
import math
import http

let nums = [1, 2, 3]
let profile = {"name": "Punch", "kind": "language"}
let x = 10
let y = 5

func greet(name) {
    return "Hello ${name}"
}

if x > y {
    print(greet("builder"))
    print(nums[1] + math.sqrt(16))
    print(profile.name)
}
"""

lexer = Lexer(code)
tokens = lexer.tokenize()
parser = Parser(tokens)
ast = parser.parse()
interpreter = Interpreter()
for stmt in ast:
    interpreter.visit(stmt)
