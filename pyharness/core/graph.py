class StateGraph:
    def __init__(self, nodes, edges, directory):
        self.nodes, self.edges, self.directory = nodes, edges, directory

    def run(self, state):
        while state.status == "running":
            if state.step >= state.max_steps:
                state.status, state.error = "failed", "Maximum steps exceeded"
                state.save(self.directory)
                break
            name = state.next_node
            try:
                state = self.nodes[name](state)
                state.step += 1
                edge = self.edges[name]
                state.next_node = edge(state) if callable(edge) else edge
            except Exception as exc:
                state.error = str(exc)
                state.save(self.directory)
                raise
            state.save(self.directory)
        return state
