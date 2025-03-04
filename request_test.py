import requests

# Flask 应用的 URL
url = "http://127.0.0.1:5000/process"

# 要发送的 JSON 数据
data = {
    "stringA": "Hello, world!"
}

# 发送 POST 请求
response = requests.post(url, json=data)

# 检查响应状态码和内容
if response.status_code == 200:
    print("响应数据:", response.json())
else:
    print("请求失败，状态码:", response.status_code)
