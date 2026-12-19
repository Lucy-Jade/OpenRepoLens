"""对历史版本的 Python 源码做纯静态分析。仅读取语法树，不导入目标模块。"""

import ast

import icontract


class _Flow(ast.NodeVisitor):
    """度量单个函数体。圈复杂度采用下述统一口径，便于跨版本比较。

    基数为 1。条件、循环、异常处理分支、条件表达式各加 1；
    布尔短路每个连接符加 1；推导式每层迭代、每个过滤条件各加 1。
    match 的每个非兜底分支加 1，带守卫的通配分支也加 1。
    不额外计算 assert、with、else、finally 或模式内部的 OR。
    嵌套深度只计算控制语句块，表达式中的条件与推导式不增加深度。
    """

    _blocks = (
        ast.If, ast.For, ast.AsyncFor, ast.While, ast.With, ast.AsyncWith,
        ast.Try, ast.TryStar, ast.Match,
    )
    _decisions = (
        ast.If, ast.For, ast.AsyncFor, ast.While, ast.ExceptHandler, ast.IfExp,
    )

    def __init__(self):
        self.complexity = 1
        self.depth = 0
        self._level = 0

    def generic_visit(self, node):
        # 内层函数与方法单独计数。匿名函数没有独立记录，也不归入外层函数。
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            return
        if isinstance(node, self._decisions):
            self.complexity += 1
        elif isinstance(node, ast.BoolOp):
            self.complexity += len(node.values) - 1
        elif isinstance(node, ast.comprehension):
            self.complexity += 1 + len(node.ifs)
        elif isinstance(node, ast.match_case):
            fallback = isinstance(node.pattern, ast.MatchAs) and node.pattern.pattern is None
            if not fallback or node.guard is not None:
                self.complexity += 1

        if isinstance(node, self._blocks):
            self._level += 1
            self.depth = max(self.depth, self._level)
            for child in ast.iter_child_nodes(node):
                # Python 将 elif 存成 orelse 中的 If。与外层 if 对齐表示同一层。
                same_level = (isinstance(node, ast.If) and isinstance(child, ast.If)
                              and node.col_offset == child.col_offset)
                self._level -= int(same_level)
                self.visit(child)
                self._level += int(same_level)
            self._level -= 1
        else:
            super().generic_visit(node)


class _Module(ast.NodeVisitor):
    """沿源码顺序收集命名定义和导入，允许同名定义，以行号区分。"""

    def __init__(self):
        self.scope: list[str] = []
        self.classes = 0
        self.functions: list[dict] = []
        self.imports: set[str] = set()
        self.tests = 0

    def _inside(self, node):
        self.scope.append(node.name)
        self.generic_visit(node)
        self.scope.pop()

    def visit_ClassDef(self, node):
        self.classes += 1
        self._inside(node)

    def visit_FunctionDef(self, node):
        flow = _Flow()
        for stmt in node.body:
            flow.visit(stmt)
        args = node.args
        params = (len(args.posonlyargs) + len(args.args) + len(args.kwonlyargs)
                  + int(args.vararg is not None) + int(args.kwarg is not None))
        self.functions.append({
            "name": ".".join([*self.scope, node.name]),
            "line": node.lineno,
            "length": node.end_lineno - node.lineno + 1,
            "params": params,
            "depth": flow.depth,
            "complexity": flow.complexity,
            "overload": any(
                (isinstance(d, ast.Name) and d.id == "overload")
                or (isinstance(d, ast.Attribute) and d.attr == "overload")
                for d in node.decorator_list
            ),
        })
        self.tests += int(node.name.startswith("test_"))
        self._inside(node)

    visit_AsyncFunctionDef = visit_FunctionDef

    def visit_Import(self, node):
        self.imports.update(item.name for item in node.names)

    def visit_ImportFrom(self, node):
        prefix = "." * node.level
        if node.module:
            self.imports.add(prefix + node.module)
        else:
            # from . import utils 没有 module 字段，保留候选子模块名。
            self.imports.update(prefix + item.name for item in node.names)


@icontract.require(lambda path: bool(path), "分析时必须提供文件路径")
@icontract.ensure(lambda result: 0 <= result["tests"] <= len(result["functions"]))
@icontract.ensure(lambda result: all(
    fn["length"] > 0 and fn["complexity"] >= 1 and fn["depth"] >= 0
    for fn in result["functions"]
))
def analyze(path: str, source: bytes) -> dict:
    """分析 Git blob，语法不兼容时向调用者抛出带路径的 SyntaxError。

    loc 为物理行数，含空行、注释和文档字符串。函数长度从 def 所在行
    到最后一条语句结束行（含内层定义，不含装饰器），参数包括 self、
    *args 和 **kwargs。tests 仅按 test_ 前缀计数，不代表实际执行次数。
    imports 是所有静态导入的去重模块名，保留相对路径，未解析动态导入。
    """
    tree = ast.parse(source, filename=path)
    module = _Module()
    module.visit(tree)
    return {
        "path": path,
        "loc": len(source.splitlines()),
        "classes": module.classes,
        "functions": module.functions,
        "imports": sorted(module.imports),
        "tests": module.tests,
    }
