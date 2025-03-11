from datetime import datetime, timedelta
import re


class TimeHandler:
    # 用标准形式计算指令代号的时间
    # 包装成 TimeHandler 类以重载操作符
    # 参数:
    # start_time_str (str): 标准形式原子事件开始时间
    def __init__(self, start_time_str, time_format="%Y-%m-%dT%H:%M:%S"):
        self.time_format = time_format
        self.start_time = datetime.strptime(start_time_str, self.time_format)
    
    def _parse_duration(self, duration_str):
        total_seconds = 0
        time_units = {'h': 3600, 'm': 60, 's': 1}
        matches = re.findall(r'(\d+)([hms])', duration_str)
        for value, unit in matches:
            total_seconds += int(value) * time_units[unit]
        return total_seconds

    # 参数:
    # duration_str (str): 标准形式持续时间
    # 返回:
    # str: 标准形式指令代号开始时间
    def __add__(self, duration_str):
        total_seconds = self._parse_duration(duration_str)
        new_time = self.start_time + timedelta(seconds=total_seconds)
        return TimeHandler(new_time.strftime(self.time_format), self.time_format)
    
    # 用于返回字符串形式的时间
    def __str__(self):
        return self.start_time.strftime(self.time_format)

# 测试代码
start_time = "2025-03-06T10:00:00"
time_obj = TimeHandler(start_time)

# 使用 "+" 操作符添加时间
new_time_obj = time_obj
# 打印结果
print("原始时间:", str(time_obj), type(str(time_obj)))
print("新时间:", str(new_time_obj), type(str(new_time_obj)))
