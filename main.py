from src.lexer import tokenize

with open("test.wws", "r", encoding="utf-8") as f:
    source = f.read()

tokens = tokenize(source)

for token in tokens:
    print(token)