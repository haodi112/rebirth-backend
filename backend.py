import os
import json
import requests
from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)
CORS(
    app,
    resources={r"/api/*": {
        "origins": "https://6b2940b…--venerable-salamander-8033da.netlify.app",
        "methods": ["POST", "OPTIONS"],
        "allow_headers": ["Content-Type"]
    }}
)  # 允许前端跨域调用

# ===== 配置：正式使用建议改成环境变量 =====
API_KEY = os.getenv("LLM_API_KEY", "sk-3df873e89ba54853824ea744ccfba10b")
BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
MODEL = os.getenv("LLM_MODEL", "deepseek-chat")

SYSTEM_PROMPT = """
你是一名古风互动叙事游戏中的人物画像分析师。

你的任务是根据玩家在游戏中实际作出的选择，
生成一份有文学氛围、具体、有依据的古风人物画像。

分析必须遵守以下规则：

1. 只能依据输入中的选择记录和评分进行分析。
2. 不得编造玩家没有做过的选择、事件或剧情。
3. 必须同时分析三个维度：
   权谋倾向、情感倾向、独立倾向。
4. Python 已经计算好的分数是最终分数。
   你不能修改、重新计算或推测分数。
5. 不能只根据最高分给玩家贴标签，
   还要分析三个维度之间的组合关系。
6. 必须引用至少两个真实选择作为分析依据；
   如果记录不足两个，则引用全部记录。
7. 注意玩家的选择可能存在矛盾。
   例如，既想保护家人，又想冒险追查真相。
   不要把这种变化简单判定为不一致，
   而要解释其中可能存在的取舍。
8. 不能把游戏中的行为倾向说成现实人格诊断。
9. 语言应有古风氛围，但避免晦涩难懂。
10. 不得因为某个结局就反向编造玩家的性格。
11. 如果选择记录不足以支持某个判断，
    应明确说明证据有限。

请生成：
- 一个有古风韵味的人格称号
- 一段总体性格概述
- 三个维度的逐项解读
- 关键选择及其行为依据
- 玩家选择中体现出的内在矛盾或变化
- 一句符合游戏世界观的结语

只输出符合指定 JSON 结构的结果。`
"""


@app.route("/api/persona", methods=["POST"])
def persona():
    data = request.get_json(silent=True) or {}
    path = data.get("path", [])
    ending = data.get("ending", "")

    user_prompt = (
        f"玩家选择路径：\n{json.dumps(path, ensure_ascii=False, indent=2)}\n\n"
        f"最终结局：{ending}\n\n"
        "请生成该玩家的性格画像，只返回 JSON。"
    )

    try:
        resp = requests.post(
            f"{BASE_URL}/chat/completions",
            headers={
                "Authorization": f"Bearer {API_KEY}",
                "Content-Type": "application/json",
            },
            json={
                "model": MODEL,
                "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.7,
                "response_format": {"type": "json_object"},
            },
            timeout=25,
        )
        resp.raise_for_status()
        result = resp.json()
        content = result["choices"][0]["message"]["content"].strip()

        # 去掉模型可能带的 ```json 包裹
        if content.startswith("```"):
            content = content.strip("`")
            if content.startswith("json"):
                content = content[4:].strip()

        persona_data = json.loads(content)
        return jsonify(persona_data)

    except Exception as e:
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)