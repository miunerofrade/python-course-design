import inspect, types, typing
from pathlib import Path

TOOLS = {}

def tool(risk_level="safe"):
    def decorate(fn):
        TOOLS[fn.__name__] = (fn, risk_level)
        return fn
    return decorate

def schemas():
    result = []
    for name, (fn, _) in TOOLS.items():
        sig = inspect.signature(fn)
        hints = typing.get_type_hints(fn)
        props, required = {}, []
        for key, p in sig.parameters.items():
            if key == "workspace": continue
            props[key] = {"type": {str: "string", int: "integer", bool: "boolean", float: "number"}[hints[key]]}
            if p.default is inspect.Parameter.empty: required.append(key)
        result.append({"type": "function", "function": {"name": name, "description": fn.__doc__ or "", "parameters": {"type": "object", "properties": props, "required": required, "additionalProperties": False}}})
    return result

def validate(name, args, workspace):
    if name not in TOOLS: raise ValueError("Unknown tool: " + name)
    if not isinstance(args, dict): raise ValueError("Arguments must be an object")
    fn = TOOLS[name][0]
    sig, hints = inspect.signature(fn), typing.get_type_hints(fn)
    sig.bind(workspace, **args)
    for key, value in args.items():
        typ = hints[key]
        if type(value) is not typ: raise ValueError(f"Invalid type for {key}: expected {typ.__name__}")
        if key == "path":
            target = (workspace / value).resolve()
            if not target.is_relative_to(workspace.resolve()): raise ValueError("Path outside workspace")
