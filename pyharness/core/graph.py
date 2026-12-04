class StateGraph:
    """最小步进执行器：节点更新状态，边决定下一个节点。

    nodes 是“节点名 -> 函数”，edges 的值可以是固定节点名，
    也可以是根据当前状态返回节点名的路由函数。
    """
    def __init__(self, nodes, edges, directory):
        self.nodes, self.edges, self.directory = nodes, edges, directory

    def run(self, state):
        # waiting_approval、completed 和 failed 都会让循环停下；
        # 继续运行时直接传入加载后的 state，从 next_node 接着执行。
        while state.status == "running":
            if state.step >= state.max_steps:
                state.status, state.error = "failed", "Maximum steps exceeded"
                state.save(self.directory)
                break
            name = state.next_node
            try:
                state = self.nodes[name](state)
                state.step += 1
                # 先执行节点，再根据节点修改后的状态计算下一条边。
                edge = self.edges[name]
                state.next_node = edge(state) if callable(edge) else edge
            except Exception as exc:
                # 没走完的节点仍留在 next_node，重新运行时会再次执行它。
                # 因此节点执行一半时中断，外部副作用可能被重复执行。
                state.error = str(exc)
                state.save(self.directory)
                raise
            # 节点及路由都完成后再保存，落盘状态始终包含下一节点。
            state.save(self.directory)
        return state
