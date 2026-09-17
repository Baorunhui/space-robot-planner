from openai import OpenAI
import re
import ast
import os

def LLM(prompt):
    # 优先使用完整的 OpenAI 兼容接口地址；保留旧的 IP/PORT 配置作为回退。
    legacy_ip = os.getenv("llm_ip", "localhost")
    legacy_port = os.getenv("llm_port", "8000")
    base_url = (
        os.getenv("LLM_API_BASE_URL")
        or os.getenv("OPENAI_API_BASE_URL")
        or f"http://{legacy_ip}:{legacy_port}/v1"
    ).rstrip("/")
    api_key = (
        os.getenv("LLM_API_KEY")
        or os.getenv("OPENAI_API_KEY")
        or "EMPTY"
    )

    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
    )
    model_name = os.getenv("LLM_MODEL")
    if not model_name:
        model_name = client.models.list().data[0].id

    chat_response = client.chat.completions.create(
        model=model_name,
        messages=[
            {"role": "system", "content": "You are a helpful assistant."},
            {"role": "user", "content": prompt},
        ],
        temperature=0.5,
        extra_body={
            "repetition_penalty": 1.05,
        },
    )
    answer = chat_response.choices[0].message.content
    return answer



prompt = """
【任务描述】
你的任务是辅助完成表格的处理，输入的表格可能存在格式不规范、字段缺失等问题，你需要将输入表格转化成标准输出格式。

【输入格式】
输入的是表格的一行内容，格式为['xxx', 'xxx', 'xxx', ...]，列表中的每个元素表示该行一个cell中的文本内容。

【输出格式】
请按行处理该表格，你的输出格式一个使用python中dict数据类型的规范。

```python
{
    'type': xxx, 'time_code': xxx, 'time_offset': xxx, 'duration': xxx, 'instruct_code': xxx,
}
```
下面是关于每一行中每个字段的解释：
type: 指这一行的类型，有['head', 'note', 'content']三种取值。head指表头行，note指注释行（一般只有第一个cell有内容，没有时间代号和指令代号相关的信息），content指内容行（有时间代号或者指令代号相关的信息）。
time_code: 指起始时间代号，一般以T开头，如T0、TR3、Tx，可能为空。取值为None或者字符串。
time_offset: 指起始时间相较于时间代号的偏移量，单位是h、m、s表示时分秒，如+20s，-1m20s，需要包含偏移正负号，可能为空。取值为None或者字符串。
duration: 指单指令的持续时间，单位是h、m、s表示时分秒，如20s，1m20s，不需要正负号，注意和时间偏移量区分，可能为空。取值为None或者字符串。
instruct_code: 表示指令代号，在指令中以连续大写字母和数字组成的指令代号，一个指令中有且仅有一个指令代号。取值为None或者字符串。

【案例】
### example 1
['序号', '时间', '事件', '核心舱', '问天实验舱', '梦天实验舱', '']
```python
{'type': 'head', 'time_code': None, 'time_offset': None, 'duration': None, 'instruct_code': None}
```

### example 2
['大臂在HB适配器-12h重启(大于12h即可，若晚上重启，安排在20点前，早上重启，则7点后)', '', '', '', '', '', '']
```python
{'type': 'note', 'time_code': None, 'time_offset': None, 'duration': None, 'instruct_code': None}
```

### example 3
['', '判发\n~T0+7m20s', '', 'TP1163G大臂HB-中央控制器主断电', '', '', '']
```python
{'type': 'content', 'time_code': 'T0', 'time_offset': '+7m20s', 'duration': None, 'instruct_code': 'TP1163G'}
```

### example 4
['', 'TA2-20s', '', 'ZTA10235HCKA1G大臂转移小臂至中间构型I （90，-106，0，95，-100，-80，25）（0.50/s，0.0250/s2）规划时间：230s', '', '', '']
```python
{'type': 'content', 'time_code': 'TA2', 'time_offset': '-20s', 'duration': None, 'instruct_code': 'ZTA10235HCKA1G'}
```

### example 5
['', 'R指令序列\nTR2\n（动作持续~10m）', '', '', '', 'BM9325G 外舱门开启', '']
```python
{'type': 'content', 'time_code': 'TR2', 'time_offset': None, 'duration': '10m', 'instruct_code': 'BM9325'}
```

### example 6
['', 'TE11+2m10', '', '', '', 'BM9325G 外舱门开启', '']
```python
{'type': 'content', 'time_code': 'TE11', 'time_offset': '2m10', 'duration': None, 'instruct_code': 'BM9325'}
```

# 任务
请把下列行的数据转化要求的格式：
<row>
"""


def query(text, max_try=10):
    check_keys = ['type', 'time_code', 'time_offset', 'duration', 'instruct_code']
    result = {
        k: None for k in check_keys
    }

    for i in range(max_try):
        question = prompt.replace('<row>', text)
        answer = LLM(prompt=question)
        try: 
            pattern = re.compile(r'```python(.*?)```', re.DOTALL)
            match = pattern.findall(answer)[-1]
            result = ast.literal_eval(match)
            assert all(k in result.keys() for k in check_keys)
            assert result['type'] in ['content', 'head', 'note']
            
            if result['time_code']: 
                assert result['time_code'][0] == 'T'
                assert result['time_code'] in text
            if result['time_offset']: 
                assert result['time_offset'][0] in ['-', '+']
                assert result['time_offset'] in text
                assert result['time_code']      # 有偏移量必有时间代号
            if result['instruct_code']:
                assert result['instruct_code'] in text
                # 过滤掉中文输出
                if not all([(a.isdigit() or a.isalpha()) for a in result['instruct_code']]):
                    result['instruct_code'] = None

            if result['duration']:
                # assert result['duration'] in text
                assert result['duration'][0].isdigit()

            print(text)
            print(result)
            break
        except Exception as e:
            print(answer)
            print(text)
            print(f'解析失败，cnt={i}')
            print(e)
    return result
