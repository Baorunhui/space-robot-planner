from collections import deque

from business.atomic_events import ARM_CONFIGURATION_GRAPH

# 修正后的邻接表（确保所有连接关系正确）
adjacency_list = ARM_CONFIGURATION_GRAPH


def bfs_shortest_path(graph, start, goal):
    queue = deque([([start], [])])  # (路径, 是否边节点)
    visited = set()

    while queue:
        path, is_edge = queue.popleft()
        node = path[-1]

        if node == goal:
            return path, is_edge

        if node in visited:
            continue
        visited.add(node)

        for neighbor in graph.get(node, []):
            new_path = path + [neighbor]
            new_is_edge = is_edge + [neighbor.startswith("(")]
            queue.append((new_path, new_is_edge))

    return [], []


def plan_func(start_end, model):
    start, goal = start_end

    if start not in adjacency_list:
        return None, f"错误：起点 '{start}' 不存在。"
    if goal not in adjacency_list:
        return None, f"错误：终点 '{goal}' 不存在。"

    path, is_edge = bfs_shortest_path(adjacency_list, start, goal)

    if path:
        result = " -> ".join(path)
        return f"从节点 {start} 到节点 {goal} 的最短路径是: {result}", None
    else:
        return f"从节点 {start} 到节点 {goal} 无路径。", None


if __name__ == "__main__":
    # 测试代码
    start_end = ("HB停泊构型", "WB常态构型")
    model = "llm_model_name"
    result, error = plan_func(start_end, model)
    if error:
        print(error)
    else:
        print(result)
