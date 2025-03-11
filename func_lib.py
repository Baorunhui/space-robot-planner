# 在这个文件中增加自定义函数的实现
import numbers
import re
from datetime import datetime, timedelta

# 在 exec 可执行代码前，需要定义一些全局变量
# json_obj 捕获输出
# code_lines 捕获调用函数的方式
# time 记录用时
json_obj = []
code_lines = []
time = 0


# 检查参数的装饰器
def generate_function(*arg_types):
    def decorator(func):
        def wrapper(*args, **kwargs):
            if len(args) != len(arg_types):
                raise TypeError(f"Expected {len(arg_types)} arguments")
            for arg, arg_type in zip(args, arg_types):
                if not isinstance(arg, arg_type):
                    raise TypeError(f"Expected argument {arg} to be of type {arg_type}")
            code_lines.append(f"{func.__name__}({args},{kwargs})")
            return func(*args, **kwargs)
        return wrapper
    return decorator

# 添加自定义函数样例
# 在 @generate_function 处可以添加类型检查，以检查对应参数类型和参数数量
# 注意float只能匹配浮点数，numbers.Number既可以匹配浮点数，又可以匹配整数，推荐用它
# 调用函数的方式保存在 code_lines[-1]
# 对于要输出函数转义的自定义函数，需要把输出定向到 json_obj 中


# LLM需要使用本类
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
    # str: 标准形式开始时间
    def get_start_time(self, duration_str):
        duration_t = self._parse_duration(duration_str)
        start_time_seconds = self._get_start_time_seconds(duration_t)
        if start_time_seconds != -1:
            start_time_iso = self._seconds_to_time(start_time_seconds)
            return start_time_iso
        else:
            return "没有可用的时间段安排任务！"

# LLM不需要使用本类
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
    # TimeHandler: TimeHandler形式指令代号开始时间，需要str转换
    def __add__(self, duration_str):
        total_seconds = self._parse_duration(duration_str)
        new_time = self.start_time + timedelta(seconds=total_seconds)
        return TimeHandler(new_time.strftime(self.time_format), self.time_format)
    
    # 用于返回字符串形式的时间
    def __str__(self):
        return self.start_time.strftime(self.time_format)


@generate_function(int, float)
def add(a, b):
    return a + b

@generate_function(numbers.Number, numbers.Number)
def multiply(a, b):
    return a * b


@generate_function(str, str)
def move_to_capture_pose_linear(adapter, start_time):
    """
    - 功能：直线增量运动到适配器<adapter>的捕获位置。在光照条件不佳时使用。
    - 持续时间：40s
    """
    start_time = TimeHandler(start_time)
    json_obj.extend(
        [
            {'time': str(start_time), 'instr_func': code_lines[-1], 'instr_code': 'mtcpl_1', 'explain': '原子事件开始'},
            {'time': str(start_time+"8s"), 'instr_func': code_lines[-1], 'instr_code': 'mtcpl_2', 'explain': ''},
            {'time': str(start_time+"16s"), 'instr_func': code_lines[-1], 'instr_code': 'mtcpl_3', 'explain': ''},
            {'time': str(start_time+"24s"), 'instr_func': code_lines[-1], 'instr_code': 'mtcpl_4', 'explain': ''},
            {'time': str(start_time+"32s"), 'instr_func': code_lines[-1], 'instr_code': 'mtcpl_5', 'explain': ''},
        ]
    )

@generate_function(str)
def init_visual_servo_state(start_time):
    """
    - 功能：初始化视觉伺服状态，为视觉伺服运动做准备。需要在视觉伺服运动之前进行初始化。
    - 持续时间：2s
    """
    start_time = TimeHandler(start_time)
    json_obj.extend(
        [
            {'time': str(start_time), 'instr_func': code_lines[-1], 'instr_code': 'ivss', 'explain': '原子事件开始'},
        ]
    )

@generate_function(str, str)
def move_to_capture_pose_visual_servo(adapter, start_time):
    """
    - 功能：视觉伺服运动到适配器<adapter>的捕获位置。在光照条件良好时使用。使用前需要先初始化视觉伺服系统。
    - 持续时间：60s
    """
    start_time = TimeHandler(start_time)
    json_obj.extend(
        [
            {'time': str(start_time), 'instr_func': code_lines[-1], 'instr_code': 'mtcpvs_1', 'explain': '原子事件开始'},
            {'time': str(start_time+"12s"), 'instr_func': code_lines[-1], 'instr_code': 'mtcpvs_2', 'explain': ''},
            {'time': str(start_time+"24s"), 'instr_func': code_lines[-1], 'instr_code': 'mtcpvs_3', 'explain': ''},
            {'time': str(start_time+"36s"), 'instr_func': code_lines[-1], 'instr_code': 'mtcpvs_4', 'explain': ''},
            {'time': str(start_time+"48s"), 'instr_func': code_lines[-1], 'instr_code': 'mtcpvs_5', 'explain': ''},
        ]
    )

@generate_function(str, str, str)
def capture(end, adapter, start_time):
    """
    - 功能：使用机械臂的末端<end>捕获适配器<adapter>
    - 持续时间：10s
    """
    start_time = TimeHandler(start_time)
    json_obj.extend(
        [
            {'time': str(start_time), 'instr_func': code_lines[-1], 'instr_code': 'cp_1', 'explain': '原子事件开始'},
            {'time': str(start_time+"2s"), 'instr_func': code_lines[-1], 'instr_code': 'cp_2', 'explain': ''},
            {'time': str(start_time+"5s"), 'instr_func': code_lines[-1], 'instr_code': 'cp_3', 'explain': ''},
            {'time': str(start_time+"7s"), 'instr_func': code_lines[-1], 'instr_code': 'cp_4', 'explain': ''},
        ]
    )

@generate_function(str, str, str)
def switch(old_adapter, new_adapter, start_time):
    """
    - 功能：从适配器<old_adapter>切换到适配器<new_adapter>。
    - 持续时间：20s
    """
    start_time = TimeHandler(start_time)
    json_obj.extend(
        [
            {'time': str(start_time), 'instr_func': code_lines[-1], 'instr_code': 'sw_1', 'explain': '原子事件开始'},
            {'time': str(start_time+"7s"), 'instr_func': code_lines[-1], 'instr_code': 'sw_2', 'explain': ''},
            {'time': str(start_time+"14s"), 'instr_func': code_lines[-1], 'instr_code': 'sw_3', 'explain': ''},
        ]
    )

@generate_function(str, str, str)
def switch_check(old_adapter, new_adapter, start_time):
    """
    - 功能：检查切换是否正常完成。若在切换过程中发生故障，则使用此备保指令，默认情况下调用swich()函数之后需要调用此函数。
    - 持续时间：1s
    """
    start_time = TimeHandler(start_time)
    json_obj.extend(
        [
            {'time': str(start_time), 'instr_func': code_lines[-1], 'instr_code': 'swck', 'explain': '原子事件开始'},
        ]
    )

@generate_function(str, str, str)
def release_and_move_to_capture_pose(end, adapter, start_time):
    """
    - 功能：机械臂末端<end>释放适配器<adapter>，并控制机械臂移动至捕获位置。释放适配器后过程中会给适配器断电。
    - 持续时间：45s
    """
    start_time = TimeHandler(start_time)
    json_obj.extend(
        [
            {'time': str(start_time), 'instr_func': code_lines[-1], 'instr_code': 'ramtcp_1', 'explain': '原子事件开始'},
            {'time': str(start_time+"10s"), 'instr_func': code_lines[-1], 'instr_code': 'ramtcp_2', 'explain': ''},
            {'time': str(start_time+"20s"), 'instr_func': code_lines[-1], 'instr_code': 'ramtcp_3', 'explain': ''},
            {'time': str(start_time+"30s"), 'instr_func': code_lines[-1], 'instr_code': 'ramtcp_4', 'explain': ''},
        ]
    )    

@generate_function(str, str)
def transform(configuration, start_time):
    """
    - 功能：控制机械臂的关节运动到<configuration>指代的构型。
    - 持续时间：30s
    """
    start_time = TimeHandler(start_time)
    json_obj.extend(
        [
            {'time': str(start_time), 'instr_func': code_lines[-1], 'instr_code': 'tsfm_1', 'explain': '原子事件开始'},
            {'time': str(start_time+"8s"), 'instr_func': code_lines[-1], 'instr_code': 'tsfm_2', 'explain': ''},
            {'time': str(start_time+"16s"), 'instr_func': code_lines[-1], 'instr_code': 'tsfm_3', 'explain': ''},
            {'time': str(start_time+"24s"), 'instr_func': code_lines[-1], 'instr_code': 'tsfm_4', 'explain': ''},
        ]
    )    

@generate_function(str, str)
def set_power_off(adapter, start_time):
    """
    - 功能：关闭适配器<adapter>相关的所有电源。
    - 持续时间：5s
    """
    start_time = TimeHandler(start_time)
    json_obj.extend(
        [
            {'time': str(start_time), 'instr_func': code_lines[-1], 'instr_code': 'spoff', 'explain': '原子事件开始'},
        ]
    )    