import inspect, types, typing
from pathlib import Path

# 注册表把公开给模型的名称映射到 (Python 函数, 风险等级)。
TOOLS = {}

def tool(risk_level="safe"):
    """装饰器在模块导入时注册函数，同时保留原函数的直接调用能力。"""
    def decorate(fn):
        TOOLS[fn.__name__] = (fn, risk_level)
        return fn
    return decorate

def schemas():
    """从函数签名和类型注解生成模型可读的 Function Calling Schema。"""
    result = []
    for name, (fn, _) in TOOLS.items():
        sig = inspect.signature(fn)
        hints = typing.get_type_hints(fn)
        props, required = {}, []
        for key, p in sig.parameters.items():
            # workspace 由运行时注入，不能由模型选择或覆盖。
            if key == "workspace": continue
            props[key] = {"type": {str: "string", int: "integer", bool: "boolean", float: "number"}[hints[key]]}
            if p.default is inspect.Parameter.empty: required.append(key)
        result.append({"type": "function", "function": {"name": name, "description": fn.__doc__ or "", "parameters": {"type": "object", "properties": props, "required": required, "additionalProperties": False}}})
    return result

def validate(name, args, workspace):
    """执行前检查工具名、参数形状和路径；失败由调用节点转为工具错误。"""
    if name not in TOOLS: raise ValueError("Unknown tool: " + name)
    if not isinstance(args, dict): raise ValueError("Arguments must be an object")
    fn = TOOLS[name][0]
    sig, hints = inspect.signature(fn), typing.get_type_hints(fn)
    # bind 同时检查必填参数、未知参数，以及重复传入 workspace 的情况。
    sig.bind(workspace, **args)
    for key, value in args.items():
        typ = hints[key]
        if type(value) is not typ: raise ValueError(f"Invalid type for {key}: expected {typ.__name__}")
        # resolve 会规范化 .. 并解析现有符号链接，再判断目标是否在工作区内。
        # 这个检查只针对 path 参数，不是对 run_python 的操作系统沙箱。
        if key == "path":
            target = (workspace / value).resolve()
            if not target.is_relative_to(workspace.resolve()): raise ValueError("Path outside workspace")
