from datetime import datetime, timedelta

class ComputeTime:
    def __init__(self, available_time):
        # 初始化当前时间为0以及可用时间段
        self.current_t = 0
        self.available_time = [
            [self._time_to_seconds(a), self._time_to_seconds(b)]
            for a, b in available_time
        ]

    # 定义解析duration_t的方法，将类似"3h1m2s"转换为秒数
    def _parse_duration(self, duration_str):
        total_seconds = 0
        time_units = {'h': 3600, 'm': 60, 's': 1}
        # 提取每个单位的值
        import re
        matches = re.findall(r'(\d+)([hms])', duration_str)
        for value, unit in matches:
            total_seconds += int(value) * time_units[unit]
        return total_seconds
    
    # 定义一个将时间从ISO字符串转换为秒数
    def _time_to_seconds(self, time_str, time_format="%Y-%m-%dT%H:%M:%S"):
        time_obj = datetime.strptime(time_str, time_format)
        epoch = datetime(1970, 1, 1)
        return int((time_obj - epoch).total_seconds())

    # 定义一个将秒数转换回ISO时间字符串
    def _seconds_to_time(self, seconds, time_format="%Y-%m-%dT%H:%M:%S"):
        epoch = datetime(1970, 1, 1)
        new_time = epoch + timedelta(seconds=seconds)
        return new_time.strftime(time_format)

    # 完全用秒数计算起始时间
    # 参数:
    # duration_t (int): 秒数形式持续时间
    # 返回:
    # int: 秒数形式开始时间
    def _get_start_time_seconds(self, duration_t):
        result = -1
        for a, b in self.available_time:
            if b < self.current_t:
                continue
            if a <= self.current_t and b > self.current_t + duration_t:
                result = self.current_t
                self.current_t += duration_t
                return result
            if a > self.current_t and b > a + duration_t:
                result = a
                self.current_t = a + duration_t
                return result
        return result
    
    # 用标准形式计算起始时间
    # 参数:
    # duration_str (str): 标准形式持续时间
    # 返回:
    # int: 标准形式开始时间
    def get_start_time(self, duration_str):
        duration_t = self._parse_duration(duration_str)
        start_time_seconds = self._get_start_time_seconds(duration_t)
        if start_time_seconds != -1:
            start_time_iso = self._seconds_to_time(start_time_seconds)
            return start_time_iso
        else:
            print("没有可用的时间段安排任务！")
            return "-1"

# 测试代码
available_time = [
    ["2025-03-06T10:00:00", "2025-03-06T18:00:00"],
    ["2025-03-07T09:00:00", "2025-03-07T17:00:00"]
]

compute_time = ComputeTime(available_time)

duration_str_1 = "1h"
start_time_iso = compute_time.get_start_time(duration_str_1)
print(start_time_iso)

duration_str_2 = "1m"
start_time_iso = compute_time.get_start_time(duration_str_2)
print(start_time_iso)

duration_str_2 = "1s"
start_time_iso = compute_time.get_start_time(duration_str_2)
print(start_time_iso)