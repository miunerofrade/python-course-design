class MockProvider:
    def __init__(self, turns):
        self.turns = iter(turns)
        self.requests = []

    def chat(self, messages, tool_schemas):
        import copy
        self.requests.append(copy.deepcopy(messages))
        return next(self.turns)
