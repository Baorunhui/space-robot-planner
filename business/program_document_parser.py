# By Liu Liangsheng (USTC, SA24010031), 2025/04/24

import sys
import os
# 添加当前脚本所在目录到 sys.path
sys.path.append(os.path.dirname(__file__))

from docx import Document
import re
import argparse
from pathlib import Path
from threading import RLock
from openpyxl import load_workbook
from business.program_document_llm import *
from business.program_document_utils import *


from openpyxl.styles import Font
from openpyxl.cell.rich_text import TextBlock, CellRichText
from openpyxl.cell.text import InlineFont

"""
异常表格处理：
0 空表格
1 无表头
2 合并单元格
3 缺失号列
4 表格被合并或拆分
5 时间缺失、时间单位缺失
6 备注的特殊情况


标准格式：
序号 时间 事件 指令1 指令2 ...
"""

SEQ_COL = 0
TIME_COL = 1
EVENT_COL = 2
MODIFY_TIME = True
USE_LLM = True
complement_time_cnt = 0
_parse_lock = RLock()

def remove_replica(row):
    if len(row) < 2:
        return row
    
    new_row = [row[0]]
    for c in row[1:]:
        if c != new_row[-1]:
            new_row.append(c)
    return new_row

def remove_empty_char(row):
    return [c.replace(' ', '').replace('\n', '') for c in row]
    


def match_time_v1(text):
    time_code_pattern = r'^[A-Za-z]+[0-9]+$'
    time_pattern = r'(T[A-Za-z0-9]+)([\+\-][0-9hms]+)?' # TE10

    time_match = re.findall(time_pattern, text)
    if len(time_match):
        time_code = time_match[0][0]
        offset = time_match[0][1]
        offset = offset.replace('min', 'm')
        if not bool(re.match(time_code_pattern, time_code)): # 判定是否为字母+数字的组合
            time_code, offset  = '', ''
    else:
        time_code, offset  = '', ''
    return time_code, offset

    
def match_time_v2(text, strict=True):
    time_code_pattern = r'^T([A-Za-z]+)?(\d+)?$'     # T, T1, Tx1
    time_offset_pattern = r'^[\+\-]?(\d+h)?(\d+m)?(\d+s)?$'     # +4m30s, 10m3s, 10s, 4m20

    pattern = r'[A-Za-z0-9\+\-]+'

    time_match = re.findall(pattern, text)
    for m in time_match:
        if '+' in m:
            code, offset = m.split('+')
            offset = '+' + offset
        elif '-' in m:
            code, offset = m.split('-')
            offset = '-' + offset
        elif m[0].isdigit():
            code, offset = '', m
        else:
            code, offset = m, ''

        # time code
        if strict and len(code) == 0:
            continue
        
        if len(code) and not bool(re.match(time_code_pattern, code)): # 判定是否为字母+数字的组合
            continue

        # time offset
        _off = offset.replace('min', 'm')
        if len(_off):
            if len(code) > 0 and _off[-1].isdigit() and 's' not in _off:
                _off += 's'
            if not bool(re.match(time_offset_pattern, _off)):
                continue

        return code, offset.replace('min', 'm')
    return '', ''


        

def match_instruction(text):
    ins_pattern_0 = r'([A-Z][A-Za-z0-9]{3,})'    # 4~20
    ins_pattern = r'^([A-Z][A-Z0-9]{3,})$'    # 4~20
    
    ins_match = re.findall(ins_pattern_0, text)
    for ins_code in ins_match:
        if bool(re.match(ins_pattern, ins_code)):
            content = text.replace(ins_code, '')
            # 去除特殊字符
            content = content.lstrip('：')
            return ins_code, content
    return '', ''        
    
        

def extract_time_and_instruction(row):    
    time = [('', '')]
    instruction = [('', '')]

    for text in row:
        time_code, offset = match_time_v2(text)
        # A complete offset in the time cell may omit its inherited event code.
        if not time_code and not offset and re.fullmatch(r'[+\-]?(?:\d+h)?(?:\d+(?:min|m))?(?:\d+s)?', text) and text:
            time_code, offset = match_time_v2(text, strict=False)
        if len(time_code) + len(offset) > 0:
            time.append((time_code, offset))
        
        ins_code, ins_content = match_instruction(text)
        if len(ins_code):
            instruction.append((ins_code, ins_content))
    # print(time, instruction)
    
    t_scores = []
    for code, offset in time:
        score = 1 / (len(code) - 0.9) + len(offset)   # 时间code尽可能短，与指令code区分, 时间offset尽可能长
        t_scores.append(score)
    t_idx = t_scores.index(max(t_scores))

    i_scores = []
    for code, content in instruction:
        if len(code) > 0 and code == time[t_idx][0]:      # 与指令time_code区分
            score = -100
        else:                
            score = len(code) - 3  # 指令尽可能长，至少大于3个字符
        i_scores.append(score)
    i_idx = i_scores.index(max(i_scores))

    # print(time[t_idx], instruction[i_idx])
    return time[t_idx], instruction[i_idx]


def recognize_time(text, time_code):
    if len(text) == 0:
        return False
    
    if len(time_code) and time_code in text:
        return True
    
    if '判发' in text:
        return True
    
    if any([x in text for x in ['R指令', '序列']]):
        return True

    if re.fullmatch(r'[+\-]?(?:\d+h)?(?:\d+(?:min|m))?(?:\d+s)?', text):
        return True
    
    return False


class Item:
    def __init__(self, raw, global_id):
        self.id = global_id
        self.raw = raw
        self.row = remove_empty_char(remove_replica(raw))
        self.type = None    # head, note, empty, ins
        self.event = ''
        self.time_code = ''
        self.time_offset = ''
        self.time_duration = ''
        self.time_adjust = ''
        self.ins_code = ''
        self.ins_cont = ''
        self.is_judge = False
        self.is_R = False
        self.note = ''
        self.log = ''

        self.parse_with_rule()

    def __str__(self):
        text = ''
        text += f"Raw[{self.id}]: {self.raw}\n"
        # text += f"Remove replica: {self.row}\n"
        text += f"Parse: {self.type, (self.time_code, self.time_offset, self.time_duration), (self.ins_code, self.ins_cont), (self.is_judge, self.is_R), self.note, self.log}"
        return text  

    def parse_with_rule(self):
        nonempty = [x for x in self.raw if x != '']
        if '时间' in self.raw and '事件' in self.raw:
            self.type = 'head'
        elif nonempty and all(x == nonempty[0] for x in nonempty):
            self.type = 'note'
        elif len(self.raw) == 0 or all([x == '' for x in self.raw]):
            self.type = 'empty'
        else:
            self.parse_item()
      
    def parse_item(self):
        row = self.row
        (t_code, t_off), (i_code, i_cont) = extract_time_and_instruction(row)

        self.time_code = t_code

        if len(t_off) and t_off[-1].isdigit():
            self.time_offset = t_off.replace('min', 'm') + 's'
            self.log += '补全时间单位s.'
        else:
            self.time_offset = t_off.replace('min', 'm')    

        if len(t_code) == 0 and len(t_off) > 0:
            self.log += '时间代号缺失.' 

        self.ins_code = i_code
        self.ins_cont = i_cont.replace('\n', '').strip()

        t_idx = -1
        i_idx = -1
        for i, c in enumerate(row):
            if t_idx < 0 and recognize_time(c, t_code):
                t_idx = i
                self.is_judge = '判发' in c
                self.is_R = any(x in c for x in ['R指令', '序列'])
            
            if len(i_code) and i_code in c:
                i_idx = i
        
        if t_idx >= 0:
            if t_idx < len(row) - 1:
                self.event = row[t_idx + 1] 
            if t_idx != TIME_COL:
                self.log += f'时间列错位，当前在{t_idx+1}列.'
            # 利用LLM解析备注
            text = row[t_idx].replace(t_code, '').replace(t_off, '')
            text = text.replace('判发', '').replace('R指令', '').replace('R序列', '').replace('序列', '')
            text = re.sub(r'[\0\n~]', '', text)
            self.note = text
            duration = re.search(r'(?:动作)?持续[约~～≈]*([0-9hmsin]+)', row[t_idx])
            if duration:
                value = duration.group(1).replace('min', 'm')
                if re.fullmatch(r'(?:\d+h)?(?:\d+m)?(?:\d+s)?', value) and value:
                    self.time_duration = value
            if len(text) > 4:
                self.log += f'未解析字符串[{text}].'
            # if len(text) > 4 and USE_LLM:
            #     result = query(str(row))
            #     if result['duration'] is not None:
            #         self.time_duration = result['duration']
            #         self.log += f'使用LLM解析得到持续时间为{self.time_duration}，请核对.'
        elif i_idx > 1:
            for i in range(i_idx-1, -1, -1):
                if row[i] != '':
                    self.event = row[i]
                    break
        
        if t_idx == -1:
            unkown = []
            for c in row:
                code, off = match_time_v2(c, strict=False)
                if len(code + off) > 0:
                    unkown.append(code + off)
            if len(unkown):
                self.log += f'未解析时间{unkown}.'

    def parse_with_llm(self):
        pass


class Event:
    def __init__(self, items: list):
        assert isinstance(items, list)
        assert len(items) > 0
        self.items = items
        self.name = None
        self.time_code = None
        self.is_R = False
        self.log = ''
        
        self.parse()
        self.complemet()

    def parse(self):
        event = [item.event for item in self.items]
        event = list(set(event))
        if len(event) > 1:
            self.log += '事件名称不唯一.'
        self.name = event[0]
        
        time_code = [item.time_code for item in self.items if item.time_code != '']
        
        if len(time_code):
            time_code = list(set(time_code))
            if len(event) > 1:
                self.log += '时间代号不唯一.'
            self.time_code = time_code[0]
        else:
            self.time_code = ''
        self.is_R = any(x.is_R for x in self.items)

    def complemet(self):
        # 补全时间代号
        global complement_time_cnt
        if self.time_code == '':
            self.time_code = f'TX{complement_time_cnt}'
            self.log += '补全缺失时间代号.'
            complement_time_cnt += 1
        
        # 补全时间序列
        start_idx = 0
        for i in range(len(self.items)):
            if len(self.items[i].time_code):
                start_idx = i
                break
        
        # forward
        time_seqs = [None] * len(self.items)
        time_seqs[start_idx] = str2sec(self.items[start_idx].time_offset)
        for i in range(start_idx-1, -1, -1):
            # if self.items[i].ins_code == '':    # 指令代号为空
                # continue
            if len(self.items[i].time_offset):
                time_seqs[i] = str2sec(self.items[i].time_offset)
            elif len(self.items[i].time_duration):
                time_seqs[i] = time_seqs[i+1] - str2sec(self.items[i].time_duration)
                self.items[i].log += f'时间补全，-{self.items[i].time_duration}, 请核验持续时间是否正确.'
            elif self.items[i].is_judge:
                time_seqs[i] = time_seqs[i+1] - 60
                self.items[i].log += f'时间补全，-1m.'
            else:
                time_seqs[i] = time_seqs[i+1] - 20
                self.items[i].log += f'时间补全，-20s.'
        # backward
        for i in range(start_idx+1, len(time_seqs), 1):
            if len(self.items[i].time_code) or len(self.items[i].time_offset):    # 时间代号或时间偏移量不为空
                time_seqs[i] = str2sec(self.items[i].time_offset)
            # elif self.items[i].ins_code == '':    # 指令代号为空
                # continue
            elif len(self.items[i-1].time_duration):    # 上一条持续时间不为空
                time_seqs[i] = time_seqs[i-1] + str2sec(self.items[i-1].time_duration)
                self.items[i].log += f'时间补全，+{self.items[i-1].time_duration}, 请核验持续时间是否正确.'
            elif self.items[i-1].is_judge:      # 上一条是判发
                time_seqs[i] = time_seqs[i-1] + 60
                self.items[i].log += f'时间补全，+1m.'
            else:
                time_seqs[i] = time_seqs[i-1] + 20
                self.items[i].log += f'时间补全，+20s.'
        
        self.time_seqs = time_seqs
        print(f'[COMP] time_code: {self.time_code}, start_idx: {start_idx}, seqs: {time_seqs}')
        

    def adjust(self):
        time_seqs = self.time_seqs

        # 补全最后的等待时间
        add_end = False
        if len(self.items[-1].ins_code):
            add_end = True
            new_item = Item([], -1)
            new_item.type = 'end'
            new_item.time_code = self.time_code
            if len(self.items[-1].time_duration):
                time = time_seqs[-1] + str2sec(self.items[-1].time_duration)
                new_item.log += f'补全最后等待时间，+{self.items[-1].time_duration}, 请核验持续时间是否正确.'
            elif self.items[-1].is_judge:      # 上一条是判发
                time = time_seqs[-1] + 60
                new_item.log += f'补全最后等待时间，+1m.'
            else:
                time = time_seqs[-1] + 20
                new_item.log += f'补全最后等待时间，+20s.'
            time_seqs.append(time)
            new_item.time_offset = sec2str(time)
            self.items.append(new_item)

        # 判断是否有无效的指令
        valid = True
        for item in self.items[:-1]:
            if item.ins_code == '':
                valid = False
                break
        
        # 校验并调整时间序列
        correct = True
        for i in range(1, len(time_seqs)):
            if time_seqs[i-1] >= time_seqs[i]:
                correct = False
                self.log += '时间序列存在错误!'
                break
        
        # A bare T is the global mission epoch; keep its explicit offset.
        # Numbered/named event epochs are local blocks and are normalized.
        if valid and correct and MODIFY_TIME and self.time_code != 'T' and time_seqs[0] != 0:
            self.log += '时间修正为从0开始.'
            offset = time_seqs[0]
            time_seqs = [t - offset for t in time_seqs]
        
        self.time_seqs = time_seqs
        print(f'[ADJ] time_code: {self.time_code}, seqs: {time_seqs}, correct: {correct}, add_end: {add_end}')

    def to_table(self, add_empty_row=True):
        R_str = ''
        if self.is_R and len(self.items) <= 2:
            R_str = 'R指令'
        elif self.is_R and len(self.items) > 2:
            R_str = 'R指令序列'
        
        # 事件名
        table = [
            [self.name, '', '', '', R_str, self.log]
        ]
        gids = [-1]     # 在原表格中的id
        
        # 指令内容
        n = len(self.time_seqs)
        for i in range(n):
            t = self.time_code + sec2str(self.time_seqs[i])
            ins_code = self.items[i].ins_code
            ins_cont = self.items[i].ins_cont
            
            if i < n-1 and ins_code == '':
                self.items[i].log += '指令代号为空，请核验是否需要删除.'
            
            if i < n-1 and self.items[i].is_judge:
                other = '判发'
            elif i < n-1 and self.is_R:
                other = R_str
            else:
                other = ''
            table.append(
                [t, ins_code, '', ins_cont, other, self.items[i].log]
            )
            gids.append(self.items[i].id)
        
        # 添加空行
        if add_empty_row:
            table.append(['', '', '', '', '', ''])
            gids.append(-1)

        return table, gids

    def __str__(self):
        text = f"{self.name, self.time_code, self.is_R, self.log}"
        return text


    
def group(items: list):
    # 按照事件名称对条目进行事件分组
    if len(items) == 0:
        return []
    
    events = []
    event_items = []

    # 找到第一个不为空的事件
    # last_event = items[0]['event']
    last_event = ''
    for item in items:
        last_event = item.event
        if len(last_event): break       

    for item in items:
        if item.event == '':
            item.event = last_event     # 事件为空时，假定事件没有发生改变
            item.log += '事件名为空.' 

        if item.event != last_event:
            events.append(
                Event(event_items)
            )
            event_items = [item]
            last_event = item.event
        else:
            event_items.append(item)
    events.append(
        Event(event_items)
    )
    return events

def merge(events):
    # 合并时间代号相同的事件 
    if len(events) == 0:
        return events
    
    new_events = []
    time_codes = [e.time_code for e in events] + [None]
    last_time_code = time_codes[0]
    last_idx = 0
    for i, tc in enumerate(time_codes):
        if tc != last_time_code:    # 合并
            new_event = events[last_idx]
            for k in range(last_idx+1, i):
                new_event.items += events[k].items
                new_event.time_seqs += events[k].time_seqs
                new_event.log += '事件合并.' + events[k].log
                if new_event.name == '':
                    new_event.name = events[k].name
            new_event.adjust()
            new_events.append(new_event)
            last_idx = i
            last_time_code = tc

    return new_events



def set_font(ws, text, color='red'):
    search_str = text

    if color == 'red':
        red_font = InlineFont(color="FF0000")   # 红色字体
    elif color == 'yellow':
        red_font = InlineFont(color="F05127")   
    else:
        red_font = InlineFont(color="000000") 


    default_font = InlineFont()             # 默认字体（无格式）

    for row in ws.iter_rows():
        for cell in row:
            if isinstance(cell.value, str) and search_str in cell.value:
                parts = cell.value.split(search_str)
                rich_text = CellRichText()

                for i, part in enumerate(parts):
                    if part:
                        rich_text.append(TextBlock(default_font, part))
                    if i < len(parts) - 1:
                        rich_text.append(TextBlock(red_font, search_str))

                cell.value = rich_text


def make_excel(tables, save_path):
    head = ['特征点代号', '指令', '注入', '指令名称', '备注', 'log']
    all_tables = [head]
    colors = []
    
    for i in range(len(tables)):
        colors += [i] * (len(tables[i]) - 1) + [-1]
        all_tables += tables[i]
    
    # 创建一个新的工作簿和工作表,   
    wb = Workbook()
    ws = wb.active
    for r in all_tables:
        ws.append(r)

    width = [20, 20, 10, 30, 16, 30]
    for i, column_cells in enumerate(ws.columns):
        ws.column_dimensions[column_cells[0].column_letter].width = width[i]
    
    # 设置其他行左对齐，自动换行
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        for cell in row:
            cell.alignment = Alignment(horizontal='left', vertical='top', wrap_text=True)
    
    # 设置边框样式
    thin_border = Border(
        left=Side(style='thin'), 
        right=Side(style='thin'), 
        top=Side(style='thin'), 
        bottom=Side(style='thin')
    )

    # 设置单元格背景颜色
    fill_0 = PatternFill(start_color="EBF1DE", end_color="EBF1DE", fill_type="solid")
    fill_1 = PatternFill(start_color="DCE6F1", end_color="DCE6F1", fill_type="solid")
    fill = [fill_0, fill_1]
    
    for row in ws.iter_rows(min_row=1, max_row=1):
        for cell in row:
            cell.fill = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")

    for i, row in enumerate(ws.iter_rows(min_row=2, max_row=ws.max_row)):
        if colors[i] >= 0:
            for cell in row:
                cell.fill = fill[colors[i] % 2]

    # 应用边框样式到所有单元格
    for row in ws.iter_rows(min_row=1, max_row=ws.max_row):
        for cell in row:
            cell.border = thin_border

    set_font(ws, '核验', 'red')
    set_font(ws, '缺失', 'red')
    set_font(ws, '未解析', 'red')
    set_font(ws, '补全', 'yellow')

    # 保存修改后的工作簿
    wb.save('modified_file.xlsx')
    
    # 保存工作簿
    wb.save(save_path)
    return all_tables


def read_doc(doc_path):
    document = Document(doc_path)
    # to list
    raw_tables = [
        [[cell.text for cell in row.cells] for row in table.rows ] for table in document.tables
    ]
    return raw_tables


def read_excel(path):
    """Each worksheet is one source table; retain merged-cell semantics."""
    workbook = load_workbook(path, data_only=True)
    tables = []
    for sheet in workbook:
        rows = [[str(c.value) if c.value is not None else '' for c in row] for row in sheet]
        for merged in sheet.merged_cells.ranges:
            value = rows[merged.min_row - 1][merged.min_col - 1]
            for r in range(merged.min_row - 1, merged.max_row):
                for c in range(merged.min_col - 1, merged.max_col):
                    rows[r][c] = value
        if rows and any(any(row) for row in rows):
            tables.append(rows)
    return tables


def format(raw_tables):
    gid = 0
    tables = []
    for t in raw_tables:
        # 已经处理为标准格式的表格
        if len(t[0]) == 6 and t[0][0] != '' and t[0][1] == '' and t[0][3] == '' and all([r[2] == '' for r in t]):
            t.append([''] * 6) # add empty row
            tables.append(t)
            continue
        
        events = []
        items = []
        for r in t:
            item = Item(r, gid)
            gid += 1
            print(item)
            if item.type in ['head', 'note']:   # 遇到表头或注释行，对表格进行分段
                events += group(items)
                items = []
            elif item.type not in ['empty']:
                items.append(item)
        events += group(items)
        events = merge(events)
        for e in events:
            t, gids = e.to_table()
            tables.append(t)
    return tables

def main(src_path, out_path, ip='localhost', port='8000'):
    global complement_time_cnt
    suffix = Path(src_path).suffix.lower()
    if suffix not in {'.docx', '.xlsx'} or Path(out_path).suffix.lower() != '.xlsx':
        raise ValueError('输入须为 DOCX 或 XLSX，输出须为 XLSX')
    # The legacy event formatter allocates TX names globally. Serialize the
    # formatter and reset its counter to make repeated requests deterministic.
    with _parse_lock:
        complement_time_cnt = 0
        os.environ['llm_ip'] = ip
        os.environ['llm_port'] = port
        raw_tables = read_doc(src_path) if suffix == '.docx' else read_excel(src_path)
        return make_excel(format(raw_tables), out_path)
    

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('-s', '--src', type=str, default='./data/程序格式-1.docx', help='源文件路径')
    parser.add_argument('-o', '--out', type=str, default='./data/result.xlsx', help='输出文件路径')
    # parser.add_argument('--modify_time', type=bool, default=True, help='把时间修正为重0开始')
    # parser.add_argument('--use_llm', type=bool, default=False, help='使用LLM')
    parser.add_argument('-i', '--IP', type=str, default='localhost', help='LLM部署机器的IP地址')
    parser.add_argument('-p', '--port', type=str, default='8000', help='LLM部署机器的端口')
    args = parser.parse_args()

    # MODIFY_TIME = args.modify_time
    # MODIFY_TIME = False
    USE_LLM = False

    main(src_path=args.src, out_path=args.out, ip=args.IP, port=args.port)

    # print(args)
