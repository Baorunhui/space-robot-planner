# 在这个文件中增加自定义函数的实现
import numbers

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

class ComputeTime:
    def __init__(self, available_time):
        self.current_t = 0
        self.available_time = available_time

    def get_start_time(self, duration_t):
        result = -1
        for a,b in self.available_time:
            if b < self.current_t:
                continue
            
            if a <= self.current_t and b > self.current_t + duration_t:
                result = self.current_t
                self.current_t = self.current_t + duration_t
                return result
            
            if a > self.current_t and b > a + duration_t:
                result = a
                self.current_t = a + duration_t
                return result
            
# class ComputeTime:
#     def __init__(self):
#         self.current_t = 0

#     def get_start_time(self, duration_t):
#         result = -1
#         for a,b in available_time:
#             if b < self.current_t:
#                 continue
            
#             if a <= self.current_t and b > self.current_t + duration_t:
#                 result = self.current_t
#                 self.current_t = self.current_t + duration_t
#                 return result
            
#             if a > self.current_t and b > a + duration_t:
#                 result = a
#                 self.current_t = a + duration_t
#                 return result

@generate_function(int, float)
def add(a, b):
    return a + b

@generate_function(numbers.Number, numbers.Number)
def multiply(a, b):
    return a * b


@generate_function(str, numbers.Number)
def move_to_capture_pose_linear(adapter, start_time):
    """
    - 功能：直线增量运动到适配器<adapter>的捕获位置。在光照条件不佳时使用。
    - 持续时间：40s
    """
    json_obj.extend(
        [
            {'time': start_time, 'instr_func': code_lines[-1], 'instr_code': 'mtcpl_1', 'explain': '原子事件开始'},
            {'time': start_time+8, 'instr_func': code_lines[-1], 'instr_code': 'mtcpl_2', 'explain': ''},
            {'time': start_time+16, 'instr_func': code_lines[-1], 'instr_code': 'mtcpl_3', 'explain': ''},
            {'time': start_time+24, 'instr_func': code_lines[-1], 'instr_code': 'mtcpl_4', 'explain': ''},
            {'time': start_time+32, 'instr_func': code_lines[-1], 'instr_code': 'mtcpl_5', 'explain': ''},
        ]
    )

@generate_function(numbers.Number)
def init_visual_servo_state(start_time):
    """
    - 功能：初始化视觉伺服状态，为视觉伺服运动做准备。需要在视觉伺服运动之前进行初始化。
    - 持续时间：2s
    """
    json_obj.extend(
        [
            {'time': start_time, 'instr_func': code_lines[-1], 'instr_code': 'ivss', 'explain': '原子事件开始'},
        ]
    )

@generate_function(str, numbers.Number)
def move_to_capture_pose_visual_servo(adapter, start_time):
    """
    - 功能：视觉伺服运动到适配器<adapter>的捕获位置。在光照条件良好时使用。使用前需要先初始化视觉伺服系统。
    - 持续时间：60s
    """
    json_obj.extend(
        [
            {'time': start_time, 'instr_func': code_lines[-1], 'instr_code': 'mtcpvs_1', 'explain': '原子事件开始'},
            {'time': start_time+12, 'instr_func': code_lines[-1], 'instr_code': 'mtcpvs_2', 'explain': ''},
            {'time': start_time+24, 'instr_func': code_lines[-1], 'instr_code': 'mtcpvs_3', 'explain': ''},
            {'time': start_time+36, 'instr_func': code_lines[-1], 'instr_code': 'mtcpvs_4', 'explain': ''},
            {'time': start_time+48, 'instr_func': code_lines[-1], 'instr_code': 'mtcpvs_5', 'explain': ''},
        ]
    )

@generate_function(str, str, numbers.Number)
def capture(end, adapter, start_time):
    """
    - 功能：使用机械臂的末端<end>捕获适配器<adapter>
    - 持续时间：10s
    """
    json_obj.extend(
        [
            {'time': start_time, 'instr_func': code_lines[-1], 'instr_code': 'cp_1', 'explain': '原子事件开始'},
            {'time': start_time+2.5, 'instr_func': code_lines[-1], 'instr_code': 'cp_2', 'explain': ''},
            {'time': start_time+5, 'instr_func': code_lines[-1], 'instr_code': 'cp_3', 'explain': ''},
            {'time': start_time+7.5, 'instr_func': code_lines[-1], 'instr_code': 'cp_4', 'explain': ''},
        ]
    )

@generate_function(str, str, numbers.Number)
def switch(old_adapter, new_adapter, start_time):
    """
    - 功能：从适配器<old_adapter>切换到适配器<new_adapter>。
    - 持续时间：20s
    """
    json_obj.extend(
        [
            {'time': start_time, 'instr_func': code_lines[-1], 'instr_code': 'sw_1', 'explain': '原子事件开始'},
            {'time': start_time+7, 'instr_func': code_lines[-1], 'instr_code': 'sw_2', 'explain': ''},
            {'time': start_time+14, 'instr_func': code_lines[-1], 'instr_code': 'sw_3', 'explain': ''},
        ]
    )

@generate_function(str, str, numbers.Number)
def switch_check(old_adapter, new_adapter, start_time):
    """
    - 功能：检查切换是否正常完成。若在切换过程中发生故障，则使用此备保指令，默认情况下调用swich()函数之后需要调用此函数。
    - 持续时间：1s
    """
    json_obj.extend(
        [
            {'time': start_time, 'instr_func': code_lines[-1], 'instr_code': 'swck', 'explain': '原子事件开始'},
        ]
    )

@generate_function(str, str, numbers.Number)
def release_and_move_to_capture_pose(end, adapter, start_time):
    """
    - 功能：机械臂末端<end>释放适配器<adapter>，并控制机械臂移动至捕获位置。释放适配器后过程中会给适配器断电。
    - 持续时间：45s
    """
    json_obj.extend(
        [
            {'time': start_time, 'instr_func': code_lines[-1], 'instr_code': 'ramtcp_1', 'explain': '原子事件开始'},
            {'time': start_time+10, 'instr_func': code_lines[-1], 'instr_code': 'ramtcp_2', 'explain': ''},
            {'time': start_time+20, 'instr_func': code_lines[-1], 'instr_code': 'ramtcp_3', 'explain': ''},
            {'time': start_time+30, 'instr_func': code_lines[-1], 'instr_code': 'ramtcp_4', 'explain': ''},
        ]
    )    

@generate_function(str, numbers.Number)
def transform(configuration, start_time):
    """
    - 功能：控制机械臂的关节运动到<configuration>指代的构型。
    - 持续时间：30s
    """
    json_obj.extend(
        [
            {'time': start_time, 'instr_func': code_lines[-1], 'instr_code': 'tsfm_1', 'explain': '原子事件开始'},
            {'time': start_time+8, 'instr_func': code_lines[-1], 'instr_code': 'tsfm_2', 'explain': ''},
            {'time': start_time+16, 'instr_func': code_lines[-1], 'instr_code': 'tsfm_3', 'explain': ''},
            {'time': start_time+24, 'instr_func': code_lines[-1], 'instr_code': 'tsfm_4', 'explain': ''},
        ]
    )    

@generate_function(str, numbers.Number)
def set_power_off(adapter, start_time):
    """
    - 功能：关闭适配器<adapter>相关的所有电源。
    - 持续时间：5s
    """
    json_obj.extend(
        [
            {'time': start_time, 'instr_func': code_lines[-1], 'instr_code': 'spoff', 'explain': '原子事件开始'},
        ]
    )    