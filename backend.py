import os
import re
import json
import requests
from flask import Flask, request, jsonify
from flask_cors import CORS

app = Flask(__name__)

CORS(app)

# 全局错误处理器
@app.errorhandler(500)
def handle_500(error):
    response = jsonify({"error": "Internal Server Error"})
    response.headers.add("Access-Control-Allow-Origin", "*")
    return response, 500

API_KEY = os.getenv("LLM_API_KEY")
BASE_URL = os.getenv("LLM_BASE_URL", "https://api.deepseek.com/v1")
MODEL = os.getenv("LLM_MODEL", "deepseek-chat")


SYSTEM_PROMPT = """
你是一位精通古风叙事与性格分析的说书人兼心理侧写师。
玩家正在游玩一部古代重生题材的分支文字游戏，主角为官家嫡女崔令华。
玩家在剧情中的每一次选择都带有三个维度的评分：权谋、情感、独立。

【三个维度的定义】
1. 权谋：代表隐忍布局、借力打力、迂回试探、算计与掌控局面的倾向。
2. 情感：代表重视亲情、念旧、护短、顾全大局、以家人平安为先的倾向。
3. 独立：代表独自查证、亲自涉险、不信他人代劳、执意查明真相的倾向。

【分析规则】
1. 严格根据玩家累计的权谋、情感、独立总分、占比和最终结局生成画像，不要编造未发生的剧情。
2. 如果某一维度占比最高，应作为画像的核心性格底色；如果两项接近，要体现两者的张力与互补。
3. 语言风格偏古风、克制、有画面感，但分析必须具体、贴合选择倾向，不要空泛套话。
4. 输出必须是合法 JSON，不要输出 Markdown 代码块、注释或任何额外解释。
5. JSON 字段要求：
{
  "title": "四到六字的画像称号，如：藏锋守拙者",
  "tags": ["3到5个性格关键词"],
  "summary": "80到120字的总体评价，需点出三维度倾向与结局的关系",
  "strengths": "60字左右，指出玩家做得好的一点",
  "blindspot": "60字左右，温和指出可能忽略的风险",
  "verse": "两句古风判词，每句7到12字"
}

【固定示例一】
输入摘要：
结局：风平浪静
累计评分：权谋=7，情感=14，独立=8（共29分）
占比：权谋24%，情感48%，独立28%
主导倾向：情感

输出示例：
{
  "title": "守心护家者",
  "tags": ["重情", "稳妥", "善察", "隐忍"],
  "summary": "你以情感为底色，宁可放缓追查也要先护住家人周全。权谋与独立并用而不张扬，使你避开了最险的风波，但也让幕后之人得以暂藏暗处。",
  "strengths": "懂得取舍，能在风波中优先守住至亲，不被执念裹挟。",
  "blindspot": "过度顾全可能让你错失追查真相的最佳时机，留下后患。",
  "verse": "藏锋不为争长短，守得庭前雪满枝。"
}

【固定示例二】
输入摘要：
结局：暗影将至
累计评分：权谋=16，情感=5，独立=15（共36分）
占比：权谋44%，情感14%，独立42%
主导倾向：权谋与独立并重

输出示例：
{
  "title": "孤锋执棋者",
  "tags": ["果决", "善谋", "独立", "冒险"],
  "summary": "你以权谋与独立为双刃，宁涉险境也要亲自揭开真相。情感牵绊被你压到最低，换来步步逼近幕后，却也让暗处的敌意更早锁定你。",
  "strengths": "判断果决，善于独自布局并抓住线索不放。",
  "blindspot": "独行过深容易忽视身边人的协助与自身退路。",
  "verse": "执子入局无悔意，锋芒既露夜将临。"
}

请严格只返回一个 JSON 对象。
"""


def summarize_path(path):
    dims = ["权谋", "情感", "独立"]
    totals = {d: 0 for d in dims}
    steps = 0
    for item in path or []:
        trait = item.get("trait") or {}
        if isinstance(trait, dict):
            has_any = False
            for d in dims:
                val = trait.get(d, 0)
                try:
                    val = int(val)
                except Exception:
                    val = 0
                totals[d] += val
                if val:
                    has_any = True
            if has_any:
                steps += 1

    total_score = sum(totals.values())
    if total_score <= 0:
        percent = {d: 0 for d in dims}
        dominant = "均衡"
    else:
        percent = {d: round(totals[d] / total_score * 100) for d in dims}
        sorted_dims = sorted(dims, key=lambda x: totals[x], reverse=True)
        if totals[sorted_dims[0]] == totals[sorted_dims[1]]:
            dominant = f"{sorted_dims[0]}与{sorted_dims[1]}并重"
        else:
            dominant = sorted_dims[0]

    return {
        "totals": totals,
        "total_score": total_score,
        "percent": percent,
        "dominant": dominant,
        "steps": steps,
    }


def extract_json(text):
    if not text:
        raise ValueError("empty content")
    text = text.strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    m = re.search(r"\{.*\}", text, re.S)
    if m:
        text = m.group(0)
    return json.loads(text)


@app.route("/api/persona", methods=["POST", "OPTIONS"])
def persona():
    if request.method == "OPTIONS":
        return "", 200

    data = request.get_json(silent=True) or {}
    path = data.get("path", [])
    ending = data.get("ending", "未知结局")

    stats = summarize_path(path)

    # 动态 user 提示词尽量短，只放必要统计结果
    user_prompt = (
        f"结局：{ending}\n"
        f"累计评分：权谋={stats['totals']['权谋']}，情感={stats['totals']['情感']}，独立={stats['totals']['独立']}（共{stats['total_score']}分）\n"
        f"占比：权谋{stats['percent']['权谋']}%，情感{stats['percent']['情感']}%，独立{stats['percent']['独立']}%\n"
        f"主导倾向：{stats['dominant']}\n"
        f"有效选择步数：{stats['steps']}\n"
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
                "temperature": 0.6,
                "response_format": {"type": "json_object"},
            },
            timeout=60,
        )
        resp.raise_for_status()
        result = resp.json()

        # 打印 usage，便于在 Render Logs 查看缓存命中
        usage = result.get("usage", {})
        print("LLM_USAGE:", json.dumps(usage, ensure_ascii=False))

        content = result["choices"][0]["message"]["content"]
        persona_data = extract_json(content)

        if not isinstance(persona_data, dict) or "title" not in persona_data:
            raise ValueError("模型返回缺少必要字段")

        # 把统计信息一起返回，方便前端展示或调试
        persona_data["_stats"] = stats
        persona_data["_usage"] = usage
        return jsonify(persona_data)

    except Exception as e:
        print("PERSONA_ERROR:", repr(e))
        return jsonify({"error": str(e)}), 500


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)
