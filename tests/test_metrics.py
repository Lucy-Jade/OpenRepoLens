"""小型人工样例逐项验证语法树度量口径。"""

import unittest
from textwrap import dedent

import icontract

from lens.metrics import analyze


def sample(text):
    return analyze("src/demo.py", dedent(text).lstrip("\n").encode())


class TestMetrics(unittest.TestCase):
    def test_empty_file(self):
        self.assertEqual(sample(""), {
            "path": "src/demo.py", "loc": 0, "classes": 0,
            "functions": [], "imports": [], "tests": 0,
        })

    def test_paths_and_syntax_errors(self):
        with self.assertRaises(icontract.ViolationError):
            analyze("", b"")
        with self.assertRaises(SyntaxError) as error:
            sample("def foo(")
        self.assertEqual(error.exception.filename, "src/demo.py")

    def test_encoding_and_physical_lines(self):
        info = analyze("legacy.py", b"# coding: latin-1\r\n\r\ndef caf\xe9(): pass")
        self.assertEqual(info["loc"], 3)
        self.assertEqual(info["functions"][0]["name"], "café")

    def test_docstrings_comments_and_signatures(self):
        info = sample('''
            """def test_phantom(): pass"""
            class Box:
                @log
                async def test_eval(self, a, /, x=1, *args, b, **kw):
                    """for x in a: pass"""

                    # 不参与复杂度计算
                    return x
        ''')
        self.assertEqual((info["loc"], info["classes"], info["tests"]), (8, 1, 1))
        self.assertEqual(info["functions"], [{
            "name": "Box.test_eval", "line": 4, "length": 5, "overload": False,
            "params": 6, "complexity": 1, "depth": 0,
        }])

    def test_nested_scopes_are_independent(self):
        info = sample("""
            def outer(x):
                def inner():
                    if x and not x.ready:
                        return
                class Child:
                    def run(self):
                        while x:
                            if x.y: break
                return lambda: x or 0
        """)
        self.assertEqual([(f["name"], f["complexity"], f["depth"]) for f in info["functions"]],
                         [("outer", 1, 0), ("outer.inner", 3, 1), ("outer.Child.run", 3, 2)])

    def test_elif_does_not_add_depth(self):
        fn = sample("""
            def f(x):
                if x == 1: return 1
                elif x == 2: return 2
                elif x == 3: return 3
                else:
                    if x > 3: return 4
        """)["functions"][0]
        self.assertEqual((fn["depth"], fn["complexity"]), (2, 5))

    def test_async_loops_and_handlers(self):
        fn = sample("""
            async def f(items):
                async with session():
                    try:
                        async for item in items:
                            if item: break
                    except* ValueError:
                        pass
                    except* KeyError:
                        pass
        """)["functions"][0]
        self.assertEqual((fn["depth"], fn["complexity"]), (4, 5))

    def test_match_and_short_circuit(self):
        fn = sample("""
            def parse(x):
                match x:
                    case 1 | 2: return True
                    case _ if x and x.a and x.b: return False
                    case _: return None
        """)["functions"][0]
        self.assertEqual((fn["depth"], fn["complexity"]), (1, 5))

    def test_comprehension_and_ternary(self):
        fn = sample("""
            def rows(data):
                return [x if x else 0 for row in data if row for x in row if x != 1]
        """)["functions"][0]
        self.assertEqual((fn["depth"], fn["complexity"]), (0, 6))

    def test_imports_respect_aliases_and_relative_dots(self):
        info = sample("""
            import os, a.b as c
            from . import utils, models
            from ..helpers import foo as bar
            from external.package import *
            def f():
                import os
            raise RuntimeError("must not run")
        """)
        self.assertEqual(info["imports"],
                         ["..helpers", ".models", ".utils", "a.b", "external.package", "os"])


if __name__ == "__main__":
    unittest.main()
