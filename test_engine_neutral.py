#!/usr/bin/env python3
"""test_engine_neutral.py — 引擎中性檢查：引擎不准把客戶專屬用語當預設值。

## 為什麼要有這支

lineCRM_catcher 是**所有 pack 共用的引擎**（咖啡 光碼/brow、羽球館、團媽…）。
引擎的字串常數會變成「沒設對應 config 的 pack」的預設值，直接送到那個客人面前。

真實案例：`_DEFAULT_GREETINGS` 曾經寫死咖啡話術，而羽球館 pack 沒設
`polite_greetings` → 客人私訊邀請連結時，AI館長回「隨時想來杯只屬於你的咖啡」。

## 規則

客戶專屬文案一律放各 pack 的 `config.json` / `*_rag_rules.json` / `*faq.txt`，
引擎預設值必須中性。要加客戶行為就加**預設關閉的旋鈕**（`cfg.get("xxx")`），
不要在引擎寫死那個客戶的內容。

## 已知債務（KNOWN_DEBT）

現存的違規不是「順便修掉」，而是明確記錄下來——它們多半綁在 `groupbuy` 模式旗標
或分類正則上，要拆得動線比較大。這支測試的目的是**擋新增的違規**，不是一次清乾淨。
修掉一項就把對應的 KNOWN_DEBT 刪掉，測試會繼續守著。

## 跑

    python3 test_engine_neutral.py      # 純標準庫，不需要 venv
"""
from __future__ import annotations

import ast
import pathlib
import sys

# 各客戶的專屬用語。刻意避開太泛的詞（「豆」「場地」「菜單」）以免誤判。
CLIENT_TERMS = {
    "咖啡（光碼/brow）": ["咖啡", "拿鐵", "手沖", "選豆", "禮盒", "送禮", "客製"],
    "羽球館（迪飛）": ["羽球", "球館", "球拍", "訂場", "打球"],
    "團購（團媽）": ["團購", "團媽", "跟團", "開團"],
    "美業": ["繡眉", "紋繡", "霧眉"],
}

# 已知債務：{檔名: {用語: 為什麼還留著}}
# 這裡列出的組合不算失敗。修掉之後請刪掉對應項目，測試就會開始守它。
KNOWN_DEBT = {
    "friend_listener.py": {
        "球場": "classify_text 的場館分類正則含羽球詞彙（幾面場/球場/訂場/借拍/球拍）",
        "訂場": "同上，分類正則",
        "球拍": "同上，分類正則",
        "打球": "同上，分類正則",
        "開團": "團購指令解析 /開團 /收團，綁 groupbuy 模式旗標",
        "跟團": "商機通知文案，在 is_groupbuy 分支內",
    },
    "signup.py": {
        "團購": "團購文案綁在 groupbuy 模式旗標分支裡，尚未外化到 pack config",
        "跟團": "同上",
        "開團": "同上",
    },
    "relationship_router.py": {
        "打球": "關係規則的情境描述文字",
    },
    "venue_ai.py": {
        # ⚠️ 這條是有實際影響的債，不是純文字問題：
        # _FAQ_TEMP_KW 決定 Ollama 溫度（命中→0.1 事實模式，否則 0.3）。
        # 清單是羽球館詞彙（球拍/球鞋/穿線/磅數/租場），所以咖啡/團購 pack 的
        # 事實性問題命中不到 → 拿較高溫度 → 較容易亂編，而且不會有人察覺。
        # 修法：改成 config 旋鈕（例如 faq_temp_keywords），未設時退回目前清單。
        "球拍": "_FAQ_TEMP_KW 事實模式觸發詞是羽球館詞彙，影響其他 pack 的生成溫度",
    },
}


def _docstring_nodes(tree: ast.AST) -> set[int]:
    """收集 docstring 的 Constant 節點 id——docstring 是給開發者看的，不會送給客人。"""
    out: set[int] = set()
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = getattr(node, "body", None)
        if not body:
            continue
        first = body[0]
        if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant) \
                and isinstance(first.value.value, str):
            out.add(id(first.value))
    return out


def scan(path: pathlib.Path) -> list[tuple[int, str, str, str]]:
    """回傳 [(行號, 客戶, 用語, 字串片段)]，只看非 docstring 的字串常數。"""
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, UnicodeDecodeError) as e:
        print(f"⚠️  {path.name} 讀不了，跳過：{e}")
        return []
    skip = _docstring_nodes(tree)
    found = []
    for node in ast.walk(tree):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            continue
        if id(node) in skip:
            continue
        for client, terms in CLIENT_TERMS.items():
            for t in terms:
                if t in node.value:
                    snippet = node.value.replace("\n", " ")[:60]
                    found.append((node.lineno, client, t, snippet))
    return found


def main() -> int:
    base = pathlib.Path(__file__).resolve().parent
    violations = []
    debt_hits = 0
    for f in sorted(base.glob("*.py")):
        # 跳過測試本身，以及 macOS 用隨身碟複製時產生的 ._ 殘留檔（非真正的 .py）
        if f.name.startswith("test_") or f.name.startswith("._"):
            continue
        for lineno, client, term, snippet in scan(f):
            if term in KNOWN_DEBT.get(f.name, {}):
                debt_hits += 1
                continue
            violations.append((f.name, lineno, client, term, snippet))

    if violations:
        print("❌ 引擎出現客戶專屬用語（會變成其他 pack 的預設值送給客人）：\n")
        for name, lineno, client, term, snippet in violations:
            print(f"  {name}:{lineno}")
            print(f"    用語「{term}」屬於 {client}")
            print(f"    內容：{snippet!r}\n")
        print("修法：把這段文案移到該 pack 的 config.json，引擎預設值改中性。")
        print("若確定必須留在引擎，加進本檔 KNOWN_DEBT 並寫清楚原因。")
        return 1

    print(f"✅ 引擎中性檢查通過（已知債務 {debt_hits} 處，見 KNOWN_DEBT）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
