from pathlib import Path

from src.parser import parse
from src.runtime import Interpreter, WWSRuntimeError, BackendError


def main():
    source_path = Path(__file__).with_name("test.wws")
    source = source_path.read_text(encoding="utf-8")
    program = parse(source)
    Interpreter().interpret(program)


if __name__ == "__main__":
    try:
        main()
    except (WWSRuntimeError, BackendError) as error:
        print(error)
