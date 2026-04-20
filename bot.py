#!/usr/bin/env python3
"""
PR 日报机器人
每天定时统计指定 GitHub 仓库的昨日 PR，用 DeepSeek 生成中文摘要，发送到 Lark/飞书群。
"""

import requests
import json
from openai import OpenAI
from datetime import datetime, timedelta, timezone

# ── 配置区（修改这里）────────────────────────────────────
LARK_WEBHOOK  = "https://open.larksuite.com/open-apis/bot/v2/hook/YOUR_WEBHOOK_ID"
# 飞书用户将域名改为：https://open.feishu.cn/open-apis/bot/v2/hook/YOUR_WEBHOOK_ID

GITHUB_TOKEN  = "YOUR_GITHUB_TOKEN"       # GitHub Personal Access Token（需要 repo 权限）
GITHUB_REPO   = "your-org/your-repo"      # 格式：组织名/仓库名

DEEPSEEK_KEY  = "YOUR_DEEPSEEK_API_KEY"   # DeepSeek API Key（platform.deepseek.com）
# ─────────────────────────────────────────────────────────

gh_headers = {
    "Authorization": f"token {GITHUB_TOKEN}",
    "Accept": "application/vnd.github.v3+json",
}

ds_client = OpenAI(api_key=DEEPSEEK_KEY, base_url="https://api.deepseek.com")


def get_yesterday_prs():
    now       = datetime.now(timezone.utc)
    yesterday = now - timedelta(days=1)
    date_str  = yesterday.strftime("%Y-%m-%d")
    day_start = yesterday.replace(hour=0,  minute=0,  second=0,  microsecond=0)
    day_end   = yesterday.replace(hour=23, minute=59, second=59, microsecond=0)

    prs, page = [], 1
    while True:
        resp = requests.get(
            f"https://api.github.com/repos/{GITHUB_REPO}/pulls",
            params={"state": "all", "per_page": 100, "page": page,
                    "sort": "created", "direction": "desc"},
            headers=gh_headers, timeout=10,
        )
        resp.raise_for_status()
        items = resp.json()
        if not items:
            break
        for pr in items:
            created = datetime.fromisoformat(pr["created_at"].replace("Z", "+00:00"))
            if created < day_start:
                return prs, date_str
            if created <= day_end:
                prs.append(pr)
        page += 1

    return prs, date_str


def get_pr_detail(pr_number):
    detail = requests.get(
        f"https://api.github.com/repos/{GITHUB_REPO}/pulls/{pr_number}",
        headers=gh_headers, timeout=10,
    ).json()

    commits_resp = requests.get(
        f"https://api.github.com/repos/{GITHUB_REPO}/pulls/{pr_number}/commits",
        params={"per_page": 50},
        headers=gh_headers, timeout=10,
    ).json()

    commits = [c["commit"]["message"].split("\n")[0] for c in commits_resp]
    labels  = [l["name"] for l in detail.get("labels", [])]

    return {
        "additions":     detail.get("additions", 0),
        "deletions":     detail.get("deletions", 0),
        "changed_files": detail.get("changed_files", 0),
        "body":          (detail.get("body") or "").strip(),
        "commits":       commits,
        "labels":        labels,
    }


def summarize_pr(pr, detail):
    commits_text = "\n".join(f"  - {c}" for c in detail["commits"][:15]) or "  无"
    labels_text  = ", ".join(detail["labels"]) or "无"
    body_text    = detail["body"][:2000] if detail["body"] else "（无描述）"

    prompt = f"""你是一个资深技术产品经理，负责将 GitHub PR 信息整理成中文日报，发给非技术背景的团队成员阅读。

请根据以下 PR 信息，用中文输出四个部分。要求：语言自然流畅、准确，不要生硬翻译，不要重复废话。

PR 标题：{pr['title']}
作者：@{pr['user']['login']}
Labels：{labels_text}
代码变化：+{detail['additions']} 行 / -{detail['deletions']} 行，{detail['changed_files']} 个文件

PR 描述：
{body_text}

Commits：
{commits_text}

请严格按以下格式输出，不要加多余内容：

【中文标题】
一句话准确翻译 PR 标题，保留技术术语，可适当意译使其易懂。

【改动摘要】
2-4 句话，说清楚这个 PR 做了什么、为什么要做、解决了什么问题。基于 PR 描述和 commits 提炼，不要泛泛而谈。

【核心改动】
3-5 个要点，每行以"• "开头，具体说明技术改动内容。基于实际 commits 和描述，不要编造。

【产品意义】
1-2 句话，从用户或业务角度说明这个改动的价值。要具体，不要说"提升稳定性"这种废话。"""

    response = ds_client.chat.completions.create(
        model="deepseek-chat",
        messages=[{"role": "user", "content": prompt}],
        max_tokens=800,
    )
    return response.choices[0].message.content


def parse_summary(text):
    sections = {"中文标题": "", "改动摘要": "", "核心改动": "", "产品意义": ""}
    current, lines = None, []

    for line in text.split("\n"):
        matched = False
        for key in sections:
            if f"【{key}】" in line:
                if current and lines:
                    sections[current] = "\n".join(lines).strip()
                current, lines = key, []
                matched = True
                break
        if not matched and current:
            lines.append(line)

    if current and lines:
        sections[current] = "\n".join(lines).strip()

    return sections


def format_status(pr):
    if pr.get("merged_at"):
        return "✅ 已合并"
    if pr["state"] == "closed":
        return "🔴 已关闭"
    return "🟡 审核中"


def build_message(prs, date, details_map, summaries_map):
    merged  = sum(1 for p in prs if p.get("merged_at"))
    open_pr = sum(1 for p in prs if p["state"] == "open")
    closed  = sum(1 for p in prs if p["state"] == "closed" and not p.get("merged_at"))

    author_count = {}
    for p in prs:
        login = p["user"]["login"]
        author_count[login] = author_count.get(login, 0) + 1
    author_str = " · ".join(
        f"@{k} ×{v}" for k, v in sorted(author_count.items(), key=lambda x: -x[1])
    )

    lines = [
        f"📊 {GITHUB_REPO.split('/')[-1].upper()} PR 日报 · {date}",
        f"昨天共 {len(prs)} 个 PR｜✅ 已合并 {merged} · 🟡 审核中 {open_pr} · 🔴 已关闭 {closed}",
        f"👥 {author_str}",
    ]

    for pr in sorted(prs, key=lambda x: x["number"], reverse=True):
        num      = pr["number"]
        status   = format_status(pr)
        author   = pr["user"]["login"]
        created  = datetime.fromisoformat(pr["created_at"].replace("Z", "+00:00"))
        time_str = (created + timedelta(hours=8)).strftime("%m/%d %H:%M")
        url      = pr["html_url"]

        detail   = details_map.get(num, {})
        summary  = summaries_map.get(num, {})

        additions     = detail.get("additions", 0)
        deletions     = detail.get("deletions", 0)
        changed_files = detail.get("changed_files", 0)
        labels        = detail.get("labels", [])
        label_str     = f"  🏷️ {', '.join(labels)}" if labels else ""

        zh_title   = summary.get("中文标题", pr["title"])
        zh_summary = summary.get("改动摘要", "")
        zh_changes = summary.get("核心改动", "")
        zh_impact  = summary.get("产品意义", "")

        lines.append("\n─────────────────────")
        lines.append(f"PR #{num} · {status} · @{author} · {time_str}{label_str}")
        lines.append(f"🔗 {url}")
        lines.append(f"📌 {zh_title}")
        lines.append(f"📊 +{additions} / -{deletions} 行 · {changed_files} 个文件")

        if zh_summary:
            lines.append(f"\n📝 改动摘要：\n  {zh_summary.replace(chr(10), chr(10) + '  ')}")
        if zh_changes:
            lines.append(f"\n🔑 核心改动：\n{zh_changes}")
        if zh_impact:
            lines.append(f"\n💡 产品意义：\n  {zh_impact}")

    return "\n".join(lines)


def send_message(text):
    resp = requests.post(
        LARK_WEBHOOK,
        json={"msg_type": "text", "content": {"text": text}},
        timeout=10,
    )
    resp.raise_for_status()
    result = resp.json()
    if result.get("code") != 0:
        raise RuntimeError(f"Lark 返回错误: {result}")
    print("消息发送成功 ✓")


if __name__ == "__main__":
    print("正在获取昨日 PR...")
    prs, date = get_yesterday_prs()
    print(f"共 {len(prs)} 个 PR")

    if not prs:
        send_message(f"📊 PR 日报 · {date}\n\n昨天没有新的 PR 提交。")
    else:
        details_map, summaries_map = {}, {}
        for pr in prs:
            num = pr["number"]
            print(f"  处理 PR #{num}...")
            details_map[num] = get_pr_detail(num)
            summaries_map[num] = parse_summary(summarize_pr(pr, details_map[num]))

        text = build_message(prs, date, details_map, summaries_map)
        print("\n" + text)
        send_message(text)
