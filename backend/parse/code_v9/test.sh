#!/bin/bash

set -e # 如果有任何命令失败，则立即退出脚本

port=8000
python parse.py --src ./data/程序格式-1.docx --out ./data/data1.xlsx -p $port
python parse.py --src ./data/程序格式-2.docx --out ./data/data2.xlsx -p $port
python parse.py --src ./data/程序格式-3.docx --out ./data/data3.xlsx -p $port
python parse.py --src ./data/程序格式-4.docx --out ./data/data4.xlsx -p $port
python parse.py --src ./data/程序格式-5.docx --out ./data/data5.xlsx -p $port
python parse.py --src ./data/程序格式-6.docx --out ./data/data6.xlsx -p $port