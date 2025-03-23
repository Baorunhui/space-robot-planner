from collections import deque


# 定义邻接表
adjacency_list = {
    'HB停泊构型': ['MA常态构型', 'WA常态构型'],
    'MA常态构型': ['MB常态构型', 'HB停泊构型'],
    'MB常态构型': ['MA常态构型'],
    'WA常态构型': ['WB常态构型', 'HB停泊构型'],
    'WB常态构型': ['WA常态构型']
}

# 定义边的转移状态
directed_edges_with_states = [
    ('HB停泊构型', 'MA常态构型', 'HB组合调整构型I'),
    ('HB停泊构型', 'WA常态构型', 'HB组合调整构型I'),
    ('MA常态构型', 'MB常态构型', 'MA中间构型'),
    ('MA常态构型', 'HB停泊构型', 'HB组合调整构型I'),
    ('MB常态构型', 'MA常态构型', 'MB中间构型'),
    ('WA常态构型', 'WB常态构型', 'WA中间构型'),
    ('WA常态构型', 'HB停泊构型', 'HB组合调整构型I'),
    ('WB常态构型', 'WA常态构型', 'WB中间构型'),
]

# 边信息查找函数
def find_edge_state(start, end):
    for edge in directed_edges_with_states:
        if edge[0] == start and edge[1] == end:
            return edge[2]
    return None

# BFS 函数，用于查找最短路径
def bfs_shortest_path(graph, start, goal):
    queue = deque()
    queue.append(([start], []))  # 每项是 (节点路径, 边的状态路径)

    if start == goal:
        return [start], []

    while queue:
        path, states = queue.popleft()
        node = path[-1]

        for neighbor in graph.get(node, []):
            if neighbor not in path:
                new_path = list(path)
                new_path.append(neighbor)

                edge_state = find_edge_state(node, neighbor)
                new_states = list(states)
                new_states.append(edge_state)

                if neighbor == goal:
                    return new_path, new_states

                queue.append((new_path, new_states))

    return [], []

# 打印节点和边的混合信息
def print_path_with_edges(shortest_path, edge_states):
    # 检查路径和状态信息是否匹配
    if len(edge_states) != len(shortest_path) - 1:
        return "路径和边状态数据不一致"

    # 生成混合输出
    result = []
    for i in range(len(shortest_path) - 1):
        result.append(shortest_path[i])
        result.append(f"({edge_states[i]})")
    result.append(shortest_path[-1])  # 添加最后一个节点

    # 打印结果
    return "从节点 {} 到节点 {} 的最短路径是: {}".format(
        shortest_path[0], shortest_path[-1], " -> ".join(result)
    )

# 测试
start_node = 'MA常态构型'
goal_node = 'WA常态构型'
shortest_path, edge_states = bfs_shortest_path(adjacency_list, start_node, goal_node)

print(print_path_with_edges(shortest_path, edge_states))