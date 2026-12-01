#!/usr/bin/env python3
"""Build the shared factual snapshot used by the three design directions."""
from __future__ import annotations

import json
import re
import urllib.request
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "design-demos" / "snapshot.json"
AVATAR_DIR = ROOT / "assets" / "avatars"
AVATAR_DIR.mkdir(parents=True, exist_ok=True)

MANUAL_ZH = {
    "trustno1-coder/VIctory-NVIDIA": "面向 NVIDIA RTX 显卡优化的 Xbox 兼容层，支持 DLSS 与帧生成。",
    "stablyai/orca": "用自有订阅在桌面、手机和远程环境运行 AI 编程智能体舰队。",
    "elementalsouls/Claude-BugHunter": "Claude Code 漏洞狩猎技能包，覆盖常见安全审计与红队场景。",
    "morluto/rea": "面向智能体工作流的安全审计与代码检查工具。",
    "BaaRai/ARTEX": "帮助 AI 智能体发现、审计并修复安全问题的工具集。",
    "pingdotgg/t3code": "为 AI 编程代理设计的代码工作台与协作界面。",
    "Ebony-Vinyl/dsh-our-free-model": "可本地运行的开源模型工具集，降低大模型使用门槛。",
    "msitarzewski/agency-agents": "可配置的智能体机构与角色工作流集合。",
    "obra/superpowers": "面向智能体开发的技能框架与软件工程方法论。",
    "mattpocock/skills": "为 AI 编程助手准备的可复用技能与工作流。",
    "AttilaHuff/roblox-executor-x64": "Roblox 脚本执行与环境模拟工具，存在安全与合规风险。",
    "syscall879/nsp-box-emulator-x64": "用 Python 实现的掌机模拟器项目。",
    "chunkbuffer/gemma-3-local-ai-win64": "在 Windows 上本地运行 Gemma 3 模型的集成工具。",
    "XiaoYouChR/Ghost-Downloader-3": "集成多种下载协议的开源下载器。",
    "mvanhorn/last30days-skill": "跨 Reddit、X、YouTube、HN 与网页检索并生成有据摘要的智能体技能。",
    "Marvisak/VIctory": "Xbox 游戏兼容层项目，专注提升 PC 上的运行体验。",
    "firecrawl/firecrawl": "为智能体提供搜索、抓取与数据访问的统一基础设施。",
    "HKUDS/CLI-Anything": "把各类软件能力封装成智能体可调用的命令行工具。",
    "cathrynlavery/diagram-design": "为 Claude Code、Codex、Copilot 等智能体提供编辑级图表设计技能。",
    "zhouxiaoka/autoclip": "本地优先的 AI 视频剪辑与 MCP 服务，可把长视频自动切成短片。",
    "mjmirza/app-store-compliance": "汇总 App Store 与 Google Play 审核规则、拒稿案例和修复清单。",
    "Gathin23/cleanyourtv": "用于清理和整理电视媒体库的工具。",
    "deepseek-ai/DeepInfer": "DeepSeek 的高性能模型推理工具。",
    "wheresryan22/anatomy": "面向智能体应用的结构化工作流与组件工具。",
    "google-research/harness2": "Google Research 的智能体评测与运行框架。",
    "openai/math": "OpenAI 的数学推理与形式化证明项目。",
    "storytold/wordcraft": "用 Rust 构建的文字创作与编辑工具。",
    "Zagitta/gpu-unlock": "探索 GPU 能力解锁与计算优化的项目。",
    "tangency-labs/solidcraft": "结合智能体与 Web 界面的创作工具。",
    "seedds/nxnative": "面向原生应用开发的跨平台工具。",
    "pengchujin/aerial-tv": "Android 电视上的航拍媒体浏览与播放工具。",
    "storytold/effectcraft": "用 Rust 构建的视觉效果创作工具。",
    "storytold/cadcraft": "用 Rust 构建的 CAD 建模工具。",
    "storytold/gridcraft": "用 Rust 构建的网格与几何创作工具。",
    "Jakeschincariol/replica-skill": "面向安全审计的智能体技能与复现工作流。",
    "ly05010419/MacNativeGames": "在 macOS 上运行原生 Windows 游戏的兼容项目。",
}

CATEGORY_RULES = [
    ("Skills/MCP工具", ("skill", "mcp", "plugin", "技能", "mcp server")),
    ("AI/智能体", ("agent", "ai", "llm", "gpt", "model", "人工智能", "智能体", "大模型")),
    ("安全/审计", ("security", "audit", "vulnerab", "red-team", "pentest", "漏洞", "审计")),
    ("多媒体/视频", ("video", "audio", "image", "media", "视频", "图像", "音频")),
    ("数据/数据库", ("database", "postgres", "redis", "data", "etl", "数据库", "数据")),
    ("部署/运维", ("devops", "docker", "kubernetes", "deploy", "运维", "部署")),
    ("前端/Web", ("frontend", "react", "vue", "web", "browser", "前端")),
    ("学术/研究", ("research", "paper", "arxiv", "math", "研究", "论文")),
    ("开发工具/CLI", ("cli", "terminal", "command", "sdk", "compiler", "tool", "开发工具")),
]

CATEGORY_COLORS = {
    "Skills/MCP工具": "#7c3aed",
    "AI/智能体": "#0f766e",
    "安全/审计": "#b91c1c",
    "多媒体/视频": "#be185d",
    "数据/数据库": "#1d4ed8",
    "部署/运维": "#9a3412",
    "前端/Web": "#0369a1",
    "学术/研究": "#6d28d9",
    "开发工具/CLI": "#374151",
    "其他": "#6b7280",
}


def categories(item: dict) -> list[str]:
    text = " ".join([
        item.get("fullName", ""), item.get("description", ""),
        " ".join(item.get("topics", [])), " ".join(item.get("tags", [])),
    ]).lower()
    found = [name for name, words in CATEGORY_RULES if any(word in text for word in words)]
    if not found:
        found = ["其他"]
    return found[:3]


def statuses(item: dict, period_stars: int) -> list[str]:
    result = []
    created = item.get("createdAt", "")
    try:
        age = (date.today() - date.fromisoformat(created[:10])).days
    except Exception:
        age = 9999
    if age < 90 and period_stars >= 500:
        result.append("新项目爆发")
    delta = item.get("rankDelta")
    if (isinstance(delta, int) and delta > 0) or item.get("presentPrevious"):
        result.append("持续上升")
    pushed = item.get("pushedAt", "")
    try:
        recent_commit = (date.today() - date.fromisoformat(pushed[:10])).days <= 30
    except Exception:
        recent_commit = False
    if item.get("license") and recent_commit:
        result.append("生产可用")
    text = (item.get("description", "") + " " + " ".join(item.get("topics", []))).lower()
    if "good-first-issue" in text or "good first issue" in text:
        result.append("新手友好")
    return result or ["观察"]


def load_previous(period: str) -> dict[str, int]:
    candidates = sorted((ROOT / "data" / "archive" / period).glob("*.json"))
    if not candidates:
        return {}
    data = json.loads(candidates[-1].read_text())
    return {x["fullName"]: x["rank"] for x in data.get("items", [])}


def download_avatar(item: dict) -> str:
    owner = re.sub(r"[^A-Za-z0-9_.-]", "_", item.get("owner", "unknown"))
    target = AVATAR_DIR / f"{owner}.png"
    if not target.exists():
        url = item.get("ownerAvatar")
        if url:
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "StarPulse-prototype"})
                with urllib.request.urlopen(req, timeout=12) as response:
                    target.write_bytes(response.read())
            except Exception:
                return ""
    return f"assets/avatars/{owner}.png" if target.exists() else ""


def main() -> None:
    payload = {"generatedAt": datetime.now().isoformat(timespec="seconds"), "periods": {}}
    for period in ("daily", "weekly", "monthly"):
        data = json.loads((ROOT / "data" / f"{period}.json").read_text())
        previous = load_previous(period)
        items = []
        for source in data.get("items", [])[:20]:
            item = dict(source)
            old_rank = previous.get(item["fullName"])
            item["rankDelta"] = (old_rank - item["rank"]) if old_rank else None
            item["presentPrevious"] = bool(old_rank)
            item["categories"] = categories(item)
            item["statuses"] = statuses(item, item.get("periodStars", 0))
            item["category"] = item["categories"][0]
            item["summaryZh"] = MANUAL_ZH.get(item["fullName"], item.get("description", "暂无介绍"))
            item["summaryIsTranslation"] = item["fullName"] in MANUAL_ZH
            item["avatar"] = download_avatar(item)
            item["growthPercent"] = round(item.get("periodStars", 0) / max(item.get("stars", 1), 1) * 100, 1)
            items.append(item)
        payload["periods"][period] = {
            "label": {"daily": "日榜", "weekly": "周榜", "monthly": "月榜"}[period],
            "window": {"daily": "近 24 小时", "weekly": "近 7 天", "monthly": "近 30 天"}[period],
            "updatedAt": data.get("updatedAt"),
            "items": items,
        }
    OUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2))
    print(f"Wrote {OUT} ({OUT.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
