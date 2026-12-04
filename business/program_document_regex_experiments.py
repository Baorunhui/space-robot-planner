import re

"""
T+10s, TE10, 4m30s, T2+3m40, T+2min50s
"""

# text = 'T+10s, TE10, 4m30s, T2+3m40, T+2min50s'


# pattern_1 = r'[A-Za-z0-9\+\-]+'
# match_1 = re.findall(pattern_1, text)

# time_code_pattern = r'^[A-Za-z]+([0-9]+)?$'
# time_offset_pattern = r'^[0-9]+'


# print(match_1)
# for t1 in match_1:
#     if '+' in t1:
#         code, offset =  t1.split('+')
#         offset = '+' + offset
#     elif '-' in match_1:
#         code, offset =  t1.split('-')
#         offset = '-' + offset
#     elif t1[0].isdigit():
#         code, offset = '', t1
#     else:
#         code, offset = t1, ''

#     offset = offset.replace('min', 'm')
    
#     print(code, offset)



def match_time_v2(text):
    time_code_pattern = r'^T([A-Za-z]+)?([0-9]+)?$'     # T, T1, Tx1
    time_offset_pattern = r'^[\+\-]?(\d+h)?(\d+m)?(\d+s)?$'     # +4m30s, 10m3s, 10s, 4m20

    pattern = r'[A-Za-z0-9\+\-]+'

    time_match = re.findall(pattern, text)
    for m in time_match:
        if '+' in m:
            code, offset = m.split('+')
        elif '-' in m:
            code, offset = m.split('-')
        elif m[0].isdigit():
            code, offset = '', m
        else:
            code, offset = m, ''

        # time code
        if len(code) and not bool(re.match(time_code_pattern, code)): # 判定是否为字母+数字的组合
            continue

        # time offset
        _off = offset.replace('min', 'm')
        if len(_off):
            if _off[-1].isdigit() and 's' not in _off:
                _off += 's'
            if not bool(re.match(time_offset_pattern, _off)):
                continue

        return code, offset
    return '', ''


def match_time_v3(text):
    time_code_pattern = r'^T([A-Za-z]+)?([0-9]+)?$'     # T, T1, Tx1
    time_offset_pattern = r'^[\+\-]?(\d+h)?(\d+m)?(\d+s)?$'     # +4m30s, 10m3s, 10s, 4m20

    pattern = r'[A-Za-z0-9\+\-]+'

    time_match = re.findall(pattern, text)
    for m in time_match:
        if '+' in m:
            code, offset = m.split('+')
        elif '-' in m:
            code, offset = m.split('-')
        elif m[0].isdigit():
            code, offset = '', m
        else:
            code, offset = m, ''

        # time code
        if len(code) == 0 or not bool(re.match(time_code_pattern, code)): # 判定是否为字母+数字的组合
            continue

        # time offset
        _off = offset.replace('min', 'm')
        if len(_off):
            if _off[-1].isdigit() and 's' not in _off:
                _off += 's'
            if not bool(re.match(time_offset_pattern, _off)):
                continue

        return code, offset
    return '', ''

print(match_time_v3('2min55'))
    
    


