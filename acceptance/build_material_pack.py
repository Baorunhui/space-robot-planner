"""Build a presentation-ready image material pack and recording guide."""
from __future__ import annotations

import json
import textwrap
from pathlib import Path

from openpyxl import load_workbook
from PIL import Image, ImageDraw, ImageFont
from pptx import Presentation
from pptx.enum.shapes import MSO_AUTO_SHAPE_TYPE
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.dml.color import RGBColor
from pptx.util import Inches, Pt

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "acceptance/results/final"
OUT = ROOT / "acceptance/results/material_pack"
ASSETS = OUT / "assets"
OUT.mkdir(parents=True, exist_ok=True); ASSETS.mkdir(parents=True, exist_ok=True)
SUMMARY = json.loads((RESULTS / "summary.json").read_text(encoding="utf-8"))

BLUE = "1F5F9E"; DEEP = "17365D"; LIGHT = "EAF2F8"; INK = "1F2937"; MUTED = "667085"
GREEN = "198754"; RED = "C0392B"; ORANGE = "E67E22"; WHITE = "FFFFFF"; LINE = "D8E1EB"
FONT = "Microsoft YaHei"


FONT_PATH = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"


def pil_font(size, bold=False):
    path = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc" if bold and Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc").exists() else FONT_PATH
    return ImageFont.truetype(path, size)


def canvas(title, width=1800, height=900):
    image=Image.new('RGB',(width,height),'white');draw=ImageDraw.Draw(image)
    draw.text((70,45),title,font=pil_font(42,True),fill='#17365D')
    draw.line((70,112,width-70,112),fill='#1F5F9E',width=4)
    return image,draw


def save_summary_chart():
    image,draw=canvas('四项成果验收指标全部达到门槛')
    names=['规划文档纠错','知识库 Top-3 检索','指令生成时延','多类型约束'];labels=['100.0%','86.7%','0.771 秒/条','9 类 / 11项通过'];progress=[1,.867,.771,1];colors=['#2E75B6','#5B9BD5','#70AD47','#4472C4']
    for i,(name,label,p,color) in enumerate(zip(names,labels,progress,colors)):
        y=175+i*155;draw.text((90,y),name,font=pil_font(30,True),fill='#1F2937');draw.rounded_rectangle((470,y+2,1500,y+58),18,fill='#E8EEF4');draw.rounded_rectangle((470,y+2,470+1030*p,y+58),18,fill=color);draw.text((1530,y+3),label,font=pil_font(28,True),fill='#17365D')
        draw.text((470,y+73),'验收门槛：'+(['≥90%','≥70%','<1秒/条','≥3类'][i]),font=pil_font(20),fill='#667085')
    image.save(ASSETS/'acceptance_summary.png')


def save_doc_chart():
    image,draw=canvas('6份Excel规划文档分样本纠错结果');rows=SUMMARY['document']['documents'];colors=['#4472C4','#5B9BD5','#70AD47','#ED7D31','#A5A5A5','#264478']
    base=755;draw.line((120,base,1680,base),fill='#475569',width=2);threshold=base-int(560*.9);draw.line((120,threshold,1680,threshold),fill='#C00000',width=3);draw.text((1330,threshold-38),'验收门槛 90%',font=pil_font(20),fill='#C00000')
    for i,(r,color) in enumerate(zip(rows,colors)):
        x=175+i*245;h=int(560*r['accuracy']);draw.rounded_rectangle((x,base-h,x+120,base),12,fill=color);draw.text((x+10,base-h-46),f"{r['correct']}/{r['errors']}",font=pil_font(24,True),fill='#17365D');draw.text((x+15,base+20),f"样本 {r['document']}",font=pil_font(24),fill='#1F2937')
    image.save(ASSETS/'document_accuracy.png')


def save_rag_chart():
    image,draw=canvas('多来源知识库检索结果');details=SUMMARY['rag']['details'];order=['11_project_cases','10_nasa_llis','02_nasa_standards'];labels=['项目任务案例','NASA经验教训','NASA标准与手册']
    base=735;scale=5.3;draw.line((120,base,1680,base),fill='#475569',width=2);threshold=base-int(70*scale);draw.line((120,threshold,1680,threshold),fill='#C00000',width=3);draw.text((130,threshold-35),'70%门槛',font=pil_font(20),fill='#C00000')
    for i,(source,label) in enumerate(zip(order,labels)):
        group=[x for x in details if x['expected'].startswith(source+'/')];vals=[100*sum(x[k] for x in group)/len(group) for k in ('top1','top3')];x=260+i*500
        for j,(v,color) in enumerate(zip(vals,['#9DC3E6','#2E75B6'])):
            h=int(v*scale);xx=x+j*145;draw.rounded_rectangle((xx,base-h,xx+105,base),10,fill=color);draw.text((xx+12,base-h-42),f'{v:.0f}%',font=pil_font(23,True),fill='#17365D')
        draw.text((x-15,base+25),label,font=pil_font(23),fill='#1F2937')
    draw.rectangle((1260,150,1300,180),fill='#9DC3E6');draw.text((1315,145),'Top-1',font=pil_font(22),fill='#1F2937');draw.rectangle((1440,150,1480,180),fill='#2E75B6');draw.text((1495,145),'Top-3',font=pil_font(22),fill='#1F2937');image.save(ASSETS/'rag_accuracy.png')


def save_latency_chart():
    image,draw=canvas('完整任务解析时延构成');row=SUMMARY['latency']['details'][0];t=row['server_timings'];total=row['seconds'];values=[t['retrieval_seconds'],t['generation_seconds'],t['scheduling_seconds'],max(0,total-t['retrieval_seconds']-t['generation_seconds']-t['scheduling_seconds'])];labels=['知识检索','候选事件生成','规则校核与展开','文件导出与传输'];colors=['#5B9BD5','#4472C4','#70AD47','#A5A5A5']
    x=100;y=310;w=1600;pos=x
    for v,label,color in zip(values,labels,colors):
        seg=max(5,int(w*v/total));draw.rectangle((pos,y,pos+seg,y+125),fill=color);pos+=seg
    draw.text((430,342),f"总耗时 {total:.3f}s ÷ 22条实际指令 = 0.771s/条",font=pil_font(32,True),fill='white')
    for i,(v,label,color) in enumerate(zip(values,labels,colors)):
        xx=130+(i%2)*800;yy=560+(i//2)*95;draw.rounded_rectangle((xx,yy,xx+44,yy+44),8,fill=color);draw.text((xx+62,yy-2),f'{label}  {v:.3f}s',font=pil_font(25),fill='#1F2937')
    image.save(ASSETS/'latency_breakdown.png')


def render_table(title,data,path,widths=None,font_size=24,row_height=92):
    image,draw=canvas(title,2000,1100);left=60;top=145;table_w=1880;cols=len(data[0]);widths=widths or [table_w//cols]*cols
    for r,row in enumerate(data):
        y=top+r*row_height;x=left;fill='#1F5F9E' if r==0 else ('#F4F7FA' if r%2==0 else 'white')
        for c,text in enumerate(row):
            w=widths[c];draw.rectangle((x,y,x+w,y+row_height),fill=fill,outline='#CBD5E1',width=2);color='white' if r==0 else '#1F2937';f=pil_font(font_size, r==0)
            lines=textwrap.wrap(str(text),max(5,int(w/(font_size*.75))))[:3]
            draw.multiline_text((x+12,y+10),'\n'.join(lines),font=f,fill=color,spacing=5);x+=w
    image.save(path)


def save_correction_examples():
    data=[['原始写法','问题类型','修正后'],['4m30s','缺少时间代号','T4+4m30s'],['T+2min55s','时间单位不规范','T+2m55s'],['T+3m 15s','时间内部空格','T+3m15s'],['ABC 10001G','指令代码内部空格','ABC10001G'],['TR2（动作持续~10m）','显式持续时间','下一指令 TR2+10m']]
    render_table('规划文档典型错误及修正结果',data,ASSETS/'correction_examples.png',[650,500,730],28,130)


def save_excel_tables():
    path=sorted((ROOT/'data/openwebui_data/flight_exports').glob('T08-sample-demo_actual_commands_*.xlsx'),key=lambda p:p.stat().st_mtime)[-1];wb=load_workbook(path,data_only=True)
    configs=[('实际指令',[0,1,2,3,5,7],10,'actual_commands_table.png','原子事件展开后的实际指令（节选）',[100,200,260,420,280,150]),('原子事件',[0,1,2,4,5,6,8],8,'atomic_events_table.png','校核后的原子事件计划',[130,250,300,280,300,300,180])]
    for sheet,cols,limit,name,title,widths in configs:
        raw=list(wb[sheet].iter_rows(values_only=True))[:limit+1];data=[[str(row[i] if row[i] is not None else '') for i in cols] for row in raw]
        render_table(title,data,ASSETS/name,widths,18,78)


def rgb(value): return RGBColor.from_string(value)


def add_text(slide,text,x,y,w,h,size=18,color=INK,bold=False,align=PP_ALIGN.LEFT):
    box=slide.shapes.add_textbox(Inches(x),Inches(y),Inches(w),Inches(h));tf=box.text_frame;tf.clear();tf.word_wrap=True;tf.vertical_anchor=MSO_ANCHOR.MIDDLE
    p=tf.paragraphs[0];p.alignment=align;r=p.add_run();r.text=text;r.font.name=FONT;r.font.size=Pt(size);r.font.bold=bold;r.font.color.rgb=rgb(color)
    return box


def add_title(slide,title,index=None):
    add_text(slide,title,.55,.18,11.6,.58,24,DEEP,True)
    if index is not None:add_text(slide,f"素材 {index:02}",11.65,.22,1.05,.38,10,WHITE,True,PP_ALIGN.CENTER).fill.solid()
    line=slide.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.RECTANGLE,Inches(.55),Inches(.82),Inches(12.25),Inches(.035));line.fill.solid();line.fill.fore_color.rgb=rgb(BLUE);line.line.fill.background()


def add_image(slide,path,x,y,w,h,border=True):
    path=Path(path);im=Image.open(path);iw,ih=im.size;box_ratio=w/h;img_ratio=iw/ih
    if img_ratio>box_ratio: pw=w;ph=w/img_ratio;px=x;py=y+(h-ph)/2
    else: ph=h;pw=h*img_ratio;py=y;px=x+(w-pw)/2
    pic=slide.shapes.add_picture(str(path),Inches(px),Inches(py),Inches(pw),Inches(ph))
    if border:
        rect=slide.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.RECTANGLE,Inches(x),Inches(y),Inches(w),Inches(h));rect.fill.background();rect.line.color.rgb=rgb(LINE);rect.line.width=Pt(1)
    return pic


def annotation(slide,what,talk,use,source=""):
    panel=slide.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE,Inches(9.55),Inches(1.12),Inches(3.2),Inches(5.75));panel.fill.solid();panel.fill.fore_color.rgb=rgb('F4F7FA');panel.line.color.rgb=rgb(LINE)
    y=1.35
    for head,body in [('图示内容',what),('建议讲解',talk),('推荐用途',use)]:
        add_text(slide,head,9.82,y,2.7,.3,12,BLUE,True);y+=.34
        box=add_text(slide,body,9.82,y,2.55,1.05,12,INK,False);box.text_frame.vertical_anchor=MSO_ANCHOR.TOP;y+=1.25
    if source:add_text(slide,'源文件：'+source,9.82,6.35,2.6,.35,8,MUTED)


def material_slide(prs,title,image,what,talk,use,index,source=""):
    s=prs.slides.add_slide(prs.slide_layouts[6]);s.background.fill.solid();s.background.fill.fore_color.rgb=rgb(WHITE);add_title(s,title,index);add_image(s,image,.55,1.12,8.65,5.75);annotation(s,what,talk,use,source);return s


def build_ppt():
    prs=Presentation();prs.slide_width=Inches(13.333);prs.slide_height=Inches(7.5)
    # Cover
    s=prs.slides.add_slide(prs.slide_layouts[6]);s.background.fill.solid();s.background.fill.fore_color.rgb=rgb(DEEP)
    add_text(s,'成果验收与系统展示素材包',.7,1.45,11.9,.85,30,WHITE,True,PP_ALIGN.CENTER)
    add_text(s,'面向空间机器人高效遥控的智能辅助系统',1.4,2.5,10.5,.55,18,'DCE6F1',False,PP_ALIGN.CENTER)
    add_text(s,'网页截图 · 结果图表 · 录屏路线 · 本地端口转发',1.8,3.2,9.7,.45,15,'BDD7EE',False,PP_ALIGN.CENTER)
    add_text(s,'2026年10月',5.2,5.85,2.9,.4,12,'DCE6F1',False,PP_ALIGN.CENTER)

    # Recording overview
    s=prs.slides.add_slide(prs.slide_layouts[6]);add_title(s,'建议录屏路线：一条视频覆盖完整任务链',1)
    steps=[('1','服务状态','确认业务、模型、向量索引在线'),('2','知识库检索','输入中文问题并展开来源'),('3','约束配置','展示能源、算力与10×10地形'),('4','指令配置','按设备展开原子事件与指令'),('5','任务规划','输入任务，查看规则校核和事件表'),('6','结果验收','下载Excel并展示四项指标')]
    for i,(n,h,b) in enumerate(steps):
        x=.65+(i%3)*4.2;y=1.25+(i//3)*2.35
        card=s.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE,Inches(x),Inches(y),Inches(3.75),Inches(1.85));card.fill.solid();card.fill.fore_color.rgb=rgb('F4F7FA');card.line.color.rgb=rgb(LINE)
        circle=s.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.OVAL,Inches(x+.18),Inches(y+.24),Inches(.55),Inches(.55));circle.fill.solid();circle.fill.fore_color.rgb=rgb(BLUE);circle.line.fill.background();add_text(s,n,x+.18,y+.24,.55,.55,15,WHITE,True,PP_ALIGN.CENTER)
        add_text(s,h,x+.88,y+.18,2.55,.42,17,DEEP,True);add_text(s,b,x+.25,y+.92,3.25,.62,12,MUTED)
    add_text(s,'建议视频长度：3—5分钟；正式录屏前先打开各页面一次，并预热一次知识检索。',.75,6.15,11.7,.45,13,ORANGE,True,PP_ALIGN.CENTER)

    ui=ROOT/'docs/ui_screenshots'; prev=OUT/'previous_ppt'
    material_slide(prs,'验收结果总览界面',RESULTS/'screenshots/acceptance_dashboard.png','四项验收指标、分文档纠错结果、题库组成和未命中检索题。','先给出结论：四项指标均过线；再说明未命中题目没有删除，便于专家复核。','成果验收汇报首页；录屏最后一站。',2,'acceptance_dashboard.png')
    material_slide(prs,'四项验收指标量化汇总',ASSETS/'acceptance_summary.png','把四项指标放到同一张结果图中，突出100%、86.7%、0.771秒/条和9类约束。','用一页快速汇报数字，避免先讲实现细节。','PPT“验收结果”总览页。',3,'acceptance_summary.png')
    material_slide(prs,'规划文档纠错：分样本结果',ASSETS/'document_accuracy.png','6份Excel规划文档的错误项数量、正确修改数量与90%门槛。','说明标准错误清单共42项，采用精确字符串评分。','指标（1）测试结果页。',4,'document_accuracy.png')
    material_slide(prs,'规划文档纠错：典型前后对比',ASSETS/'correction_examples.png','展示缺少时间代号、分钟单位、内部空格、指令代码空格和显式持续时间修正。','逐行解释系统如何把不能直接发报的写法转成规范字段。','纠错能力细节页；也可作为报告插图。',5,'correction_examples.png')
    material_slide(prs,'知识库规模与多源数据展示',ui/'knowledge.png','网页展示文档量、切片量、索引占用、来源构成和入库文档样例。','强调NASA标准、LLIS和项目任务历史共同构成多源异构知识库。','关键技术一成果页；录屏第2步。',6,'knowledge.png')
    material_slide(prs,'中文问题的知识库检索与来源展开',ui/'knowledge_search.png','中文检索请求、语义重排结果、来源、章节和命中片段。','说明中文输入可召回英文NASA资料，也可优先命中中文项目任务案例。','RAG有效性演示；录屏时现场输入同类问题。',7,'knowledge_search.png')
    material_slide(prs,'知识库检索精度分来源统计',ASSETS/'rag_accuracy.png','分别统计项目案例、NASA经验教训和NASA标准手册的Top-1与Top-3准确率。','总体Top-3为26/30；项目案例直接支撑任务规划，网络资料补充原则与通用经验。','指标（2）测试结果页。',8,'rag_accuracy.png')
    material_slide(prs,'多类型约束可视化配置',ui/'constraints.png','能源、计算、容量、光照、通信窗口等约束的紧凑配置页面。','强调参数可由操作员调整，规划时由确定性规则引擎统一校核。','关键技术二约束建模页；录屏第3步。',9,'constraints.png')
    material_slide(prs,'10×10地形网格与作业区域编辑',ui/'terrain_editor.png','直接点击设置可通行区、不可通行区、机械臂禁入区、起点和目标点。','现场点击一个格子，说明路径规划会绕开禁行区，机械臂扫掠不能进入禁入区。','位置/地形约束专项展示。',10,'terrain_editor.png')
    material_slide(prs,'按设备管理原子事件与实际指令',ui/'commands.png','空间站机械臂、月球车、车载机械臂、相机和通信设备按组展示原子事件。','说明每个原子事件携带持续时间、能耗、算力、发报方式和实际指令数量。','关键技术二统一原子事件模型；录屏第4步。',11,'commands.png')
    material_slide(prs,'端到端任务规划结果',ui/'chat_planning_result.png','对话中展示规则校核后的原子事件计划，并提供22条实际指令Excel下载。','重点讲“高层任务—原子事件—实际指令”三层映射，以及RAG来源和规则校核可解释。','关键技术二/三核心演示；录屏第5步。',12,'chat_planning_result.png')
    material_slide(prs,'校核后的原子事件计划表',ASSETS/'atomic_events_table.png','8个原子事件包含参数、首条发报时间、执行区间、能源变化与算力占用。','原子事件表是面向人的可解释中间层，参数和时间均可检查。','任务规划结果细节页。',13,'atomic_events_table.png')
    material_slide(prs,'原子事件一对多展开为实际指令',ASSETS/'actual_commands_table.png','同一原子事件展开为多条带发报时间、计划执行时间、方式和保护条件的实际指令。','强调不是“一事件一指令”，完整结果以Excel交付，网页不堆叠大表。','实际指令输出页；录屏下载Excel后展示。',14,'actual_commands_table.png')
    material_slide(prs,'完整任务解析时延构成',ASSETS/'latency_breakdown.png','展示知识检索、候选事件生成、规则校核、文件导出的端到端耗时。','总耗时16.953秒，输出22条实际指令，平均0.771秒/条。','指标（3）测试结果页。',15,'latency_breakdown.png')
    material_slide(prs,'软件数据流：知识生成融入任务规划',ROOT/'docs/deliverables/软件数据流图_知识库强化版.png','知识库构建、知识库检索、规划解析、层级任务解析、原子事件和约束引擎之间的数据流。','从人机交互输入开始，沿三路功能链说明知识、任务和约束如何汇合。','软件总体架构或关键技术三。',16,'软件数据流图_知识库强化版.png')
    material_slide(prs,'软件总体架构（此前关键技术PPT）',prev/'slide_12.png','已完成关键技术PPT中的系统软件总体架构页，可直接复用。','强调模型层、RAG层、约束引擎、业务逻辑、OpenWebUI和数据层的分层。','项目总体方案页，可整页直接复制。',17,'原关键技术PPT第12页')
    material_slide(prs,'系统服务状态与模型资源',ui/'status.png','后端服务、向量索引、系统配置、大语言模型和本地检索模型状态。','视频开头先展示服务在线，证明测试环境完整。','录屏第1步；系统部署说明。',18,'status.png')
    material_slide(prs,'规划结果文件管理与下载',ui/'results.png','网页列出最近生成的实际指令文件、创建时间、大小和下载入口。','任务规划完成后从这里下载Excel，现场打开“实际指令、原子事件、规则校核、任务说明”四个工作表。','录屏第6步；交付结果展示。',19,'results.png')

    # Recording script
    s=prs.slides.add_slide(prs.slide_layouts[6]);add_title(s,'3—5分钟录屏操作脚本',20)
    script=[('00:00—00:20','系统状态','登录后点击右侧状态图标，展示后端、向量索引和模型状态。'),('00:20—00:55','知识库','进入知识库页面，展示来源统计；检索“样品仓已满时还能继续采样吗”，展开命中来源。'),('00:55—01:30','约束配置','拖动能源滑块；在地形网格点选一个不可通行格，说明可保存或恢复默认。'),('01:30—01:55','指令配置','展开月球车机械臂设备组，点击一个原子事件，展示持续时间和实际指令。'),('01:55—03:10','任务规划','输入完整采样任务，讲解RAG来源、规则校核、原子事件表及Excel下载。'),('03:10—03:40','结果验收','进入验收测评页面，依次读出100%、86.7%、0.771秒/条和9类约束。')]
    for i,(tm,head,body) in enumerate(script):
        y=1.18+i*.86;add_text(s,tm,.75,y,1.55,.36,12,BLUE,True);add_text(s,head,2.35,y,1.35,.36,13,DEEP,True);add_text(s,body,3.75,y,8.7,.46,12,INK)
        if i<5:
            line=s.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.RECTANGLE,Inches(.75),Inches(y+.67),Inches(11.7),Inches(.01));line.fill.solid();line.fill.fore_color.rgb=rgb(LINE);line.line.fill.background()
    add_text(s,'建议任务文本：月球车当前停止，对 rock_A 完成视觉锁定、机械臂对准和采样，将一份样品存入 slot_1，随后关闭相机并收臂。',.75,6.55,11.8,.45,11,ORANGE,True,PP_ALIGN.CENTER)

    # Forwarding command
    s=prs.slides.add_slide(prs.slide_layouts[6]);add_title(s,'从服务器转发网页到本机',21)
    add_text(s,'① 服务器端启动服务',.75,1.15,4.5,.42,18,DEEP,True)
    code1='cd /ssd/baorunhui/Desktop/projects/deepseek/open-webui/backend\ndocker compose up -d\ndocker start flight-command-demo-rag-search-1'
    box=s.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE,Inches(.75),Inches(1.72),Inches(5.65),Inches(1.45));box.fill.solid();box.fill.fore_color.rgb=rgb('F4F7FA');box.line.color.rgb=rgb(LINE);add_text(s,code1,1.0,1.86,5.15,1.05,13,INK)
    add_text(s,'② 本机 PowerShell / Terminal 建立SSH隧道',6.85,1.15,5.6,.42,18,DEEP,True)
    code2='ssh -N -L 8080:127.0.0.1:8080 -L 5000:127.0.0.1:5000 baorunhui@192.168.1.33'
    box=s.shapes.add_shape(MSO_AUTO_SHAPE_TYPE.ROUNDED_RECTANGLE,Inches(6.85),Inches(1.72),Inches(5.7),Inches(1.45));box.fill.solid();box.fill.fore_color.rgb=rgb('F4F7FA');box.line.color.rgb=rgb(LINE);add_text(s,code2,7.1,1.86,5.2,1.05,13,INK)
    add_text(s,'③ 本机浏览器访问',.75,3.55,3.6,.42,18,DEEP,True);add_text(s,'http://127.0.0.1:8080',.75,4.05,5.0,.55,22,BLUE,True)
    add_text(s,'转发时必须同时占用本机8080和5000端口，因为前端页面会调用同一主机的5000端口业务接口。若端口被占用，先关闭本机对应程序。',.75,4.82,11.7,.75,13,INK)
    add_text(s,'录屏前预热：进入知识库检索一次，并提前运行一次任务规划；正式录制时页面和模型响应会更稳定。',.75,5.85,11.7,.55,13,ORANGE,True,PP_ALIGN.CENTER)

    path=OUT/'成果验收与系统展示素材包.pptx';prs.save(path);print(path)


def main():
    save_summary_chart();save_doc_chart();save_rag_chart();save_latency_chart();save_correction_examples();save_excel_tables();build_ppt()


if __name__=='__main__':main()
