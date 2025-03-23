from collections import deque
from typing import Any, Optional, Callable, Awaitable
from pydantic import BaseModel

# 定义邻接表
adjacency_list = {
    "HB停泊构型": ["MA常态构型", "WA常态构型"],
    "MA常态构型": ["MB常态构型", "HB停泊构型"],
    "MB常态构型": ["MA常态构型"],
    "WA常态构型": ["WB常态构型", "HB停泊构型"],
    "WB常态构型": ["WA常态构型"],
}

# 定义边的转移状态
directed_edges_with_states = [
    ("HB停泊构型", "MA常态构型", "HB组合调整构型I"),
    ("HB停泊构型", "WA常态构型", "HB组合调整构型I"),
    ("MA常态构型", "MB常态构型", "MA中间构型"),
    ("MA常态构型", "HB停泊构型", "HB组合调整构型I"),
    ("MB常态构型", "MA常态构型", "MB中间构型"),
    ("WA常态构型", "WB常态构型", "WA中间构型"),
    ("WA常态构型", "HB停泊构型", "HB组合调整构型I"),
    ("WB常态构型", "WA常态构型", "WB中间构型"),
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


# 得到节点和边的混合信息
def get_path_with_edges(shortest_path, edge_states):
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


class Tools:
    class UserValves(BaseModel):
        """No API keys required for path planning"""

        pass

    def __init__(self):
        pass

    async def plan_arm_path(
        self,
        start_end: tuple[str, str],  # 参数为起点和终点的元组
        __user__: dict = {},
        __event_emitter__: Optional[Callable[[Any], Awaitable[None]]] = None,
    ) -> str:
        """
        根据用户输入规划机械臂从起点到终点的最短路径。

        Args:
            start_end: 包含起点和终点的元组，例如 ('MA常态构型', 'HB停泊构型')。

        Returns:
            格式化字符串，包含从起点到终点的最短路径或错误信息。
        """
        if __event_emitter__:
            await __event_emitter__(
                {
                    "type": "status",
                    "data": {
                        "description": "正在解析输入...",
                        "done": False,
                    },
                }
            )

        try:
            # 解析用户输入
            start, goal = start_end

            # 检查起点和终点是否在邻接表中
            if start not in adjacency_list:
                return f"错误：起点节点 '{start}' 不存在于邻接表中。"
            if goal not in adjacency_list:
                return f"错误：终点节点 '{goal}' 不存在于邻接表中。"

            if __event_emitter__:
                await __event_emitter__(
                    {
                        "type": "status",
                        "data": {
                            "description": "正在规划路径...",
                            "done": False,
                        },
                    }
                )

            # 调用 BFS 函数进行路径规划
            shortest_path, edge_states = bfs_shortest_path(
                adjacency_list, start, goal
            )

            if shortest_path:
                result = get_path_with_edges(shortest_path, edge_states)
            else:
                result = f"从节点 {start} 到节点 {goal} 没有路径。"

            if __event_emitter__:
                await __event_emitter__(
                    {
                        "type": "status",
                        "data": {"description": "路径规划完成", "done": True},
                    }
                )

            return result

        except Exception as e:
            error_msg = f"路径规划时发生错误: {str(e)}"
            if __event_emitter__:
                await __event_emitter__(
                    {"type": "status", "data": {"description": error_msg, "done": True}}
                )
            return error_msg
