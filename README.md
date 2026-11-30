# 白日梦 DAYDREAM

对话式图片生成工具：先由大模型追问、补全画面信息，写成图片提示词，再调用图片模型出图。

## 功能

- 多轮追问：一句话（例如「一只猫」）自动补全主体、环境、光线、风格
- 选项回答或自由输入
- 一次给全细节时，直接整理成最终提示词
- 右侧实时显示提示词配方
- 一键调用 `gpt-image-2.6` 出图
- 支持 1:1、2:3、3:2 画幅
- 复制提示词、下载图片、新的一页

## 环境

- Python 3.10+
- 一个 OpenAI 兼容的模型中转站（示例使用 PearAPI）

## 运行

1. 复制配置模板：

```powershell
copy config.example.py config.py
```

2. 打开 `config.py`，填入你自己的 Key：

```python
BASE_URL = "https://api.pearapi.ai/v1"
API_KEY = "sk-你的Key"
LLM_MODEL = "deepseek-v4-pro-0813"
IMAGE_MODEL = "gpt-image-2.6"
```

3. 启动：

```powershell
python app.py
```

4. 浏览器打开：

```
http://127.0.0.1:8000
```

## 目录

```
app.py                          后端：对话、出图、静态文件
config.py                       本地配置（不上传）
config.example.py               配置模板
skills/image-prompt-director/   提示词导演的技能说明
static/index.html               前端页面
static/generated/               生成的图片（不上传）
```

## 注意

- `config.py` 里有 API Key，已被 `.gitignore` 忽略，不要提交。
- `static/generated/` 里是本地生成的图片，也不要提交。
- 本项目默认只监听 `127.0.0.1`，仅本机可访问。
- 如果要把服务开放到公网，请先增加登录、限流和用量控制。
