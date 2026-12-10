from src.parser import parse

with open("test.wws", "r", encoding="utf-8") as f:
    source = f.read()

tree = parse(source)

print(tree)