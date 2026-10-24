# -*- coding: utf-8 -*-
"""ApexLol 全量慢速刷新（断点续爬，防 Cloudflare）

用法:
    python scrape_all_slow.py            # 跳过已是当前版本的英雄，继续抓剩下的
    python scrape_all_slow.py --force    # 全部重抓

- 先抓一次英雄列表页拿到最新英雄（4.0 可能有新英雄），失败则用缓存里的列表
- 每个英雄之间随机等待 25~45 秒，每个英雄用全新浏览器上下文
- 被 Cloudflare 拦截：冷却 10 分钟后重试；连续 3 次被拦就停止（进度已保存，下次直接续跑）
- 进度日志: apexlol_cache/scrape_progress.log
"""
import sys
import io
import os
import time
import random
import re

sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import scrape_single as ss

LOG_FILE = os.path.join(os.path.dirname(ss.CACHE_FILE), "scrape_progress.log")
DELAY = (25, 45)
COOLDOWN = 600
MAX_BLOCKS = 3


def log(msg):
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}"
    print(line, flush=True)
    with open(LOG_FILE, "a", encoding="utf-8") as f:
        f.write(line + "\n")


def fetch_champion_list(browser):
    ctx = browser.new_context(user_agent=ss.UA, locale="zh-CN")
    try:
        page = ctx.new_page()
        page.goto("https://apexlol.info/zh/champions", wait_until="domcontentloaded", timeout=40000)
        for _ in range(6):
            page.wait_for_timeout(2000)
            if not ss._is_blocked(page):
                break
        if ss._is_blocked(page):
            raise ss.CloudflareBlocked("champion list")
        page.wait_for_timeout(2000)
        items = page.evaluate(r"""() => {
            const out = {};
            document.querySelectorAll('a[href^="/zh/champions/"]').forEach(a => {
                const id = a.getAttribute('href').split('/')[3];
                if (id && /^[A-Za-z]+$/.test(id) && !out[id]) {
                    const t = a.innerText.trim().split('\n').map(s => s.trim()).filter(Boolean);
                    out[id] = t[0] || id;
                }
            });
            return Object.entries(out).map(([id, cn]) => ({id, cn_title: cn}));
        }""")
        return items
    finally:
        ctx.close()


def main():
    force = "--force" in sys.argv
    from playwright.sync_api import sync_playwright

    cache = ss.load_cache_file()
    champion_list = cache.get("champion_list", [])

    with sync_playwright() as p:
        browser = ss.launch_browser(p)
        try:
            fresh = fetch_champion_list(browser)
            if len(fresh) >= 150:
                old_titles = {c["id"]: c.get("cn_title") for c in champion_list}
                for c in fresh:
                    if (not c["cn_title"] or c["cn_title"] == c["id"]) and old_titles.get(c["id"]):
                        c["cn_title"] = old_titles[c["id"]]
                new_ids = {c["id"] for c in fresh} - set(old_titles)
                champion_list = fresh
                ss.save_champion_list(champion_list)
                log(f"英雄列表已更新: {len(fresh)} 个" + (f"，新增 {sorted(new_ids)}" if new_ids else ""))
            else:
                log(f"英雄列表页只解析到 {len(fresh)} 个，沿用缓存列表 ({len(champion_list)} 个)")
        except Exception as e:
            log(f"英雄列表获取失败({e})，沿用缓存列表 ({len(champion_list)} 个)")
        time.sleep(random.uniform(*DELAY))

        # 当前版本：取缓存中已有 v4 数据的版本号
        version = cache.get("meta", {}).get("version", "")
        todo = []
        for c in champion_list:
            d = cache.get("champions", {}).get(c["id"], {})
            done = d.get("scraped_v4") and (not version or d.get("version") == version)
            if force or not done:
                todo.append(c)
        log(f"待抓取 {len(todo)} / {len(champion_list)} 个英雄（版本 {version or '未知'}）")

        ok = fail = blocks = 0
        for i, c in enumerate(todo, 1):
            cid = c["id"]
            while True:
                try:
                    data = ss.fetch_champion(cid, browser)
                    blocks = 0
                    if not data["synergies"] and data["total_count"] > 0:
                        log(f"[{i}/{len(todo)}] ⚠ {cid} 显示 {data['total_count']} 条但未解析到卡片，跳过")
                        fail += 1
                    else:
                        if not data.get("cn_title"):
                            data["cn_title"] = c.get("cn_title", cid)
                        ss.save_champion(cid, data)
                        if data.get("version"):
                            version = data["version"]
                        log(f"[{i}/{len(todo)}] ✅ {data['cn_title']}({cid}) {len(data['synergies'])} 条联动"
                            f" 平衡{data['balance']}")
                        ok += 1
                    break
                except ss.CloudflareBlocked:
                    blocks += 1
                    if blocks >= MAX_BLOCKS:
                        log(f"连续 {blocks} 次被 Cloudflare 拦截，停止。已成功 {ok} 个，下次运行会自动续爬。")
                        browser.close()
                        return
                    log(f"[{i}/{len(todo)}] ⛔ {cid} 被 Cloudflare 拦截，冷却 {COOLDOWN // 60} 分钟后重试")
                    time.sleep(COOLDOWN)
                except Exception as e:
                    log(f"[{i}/{len(todo)}] ❌ {cid} 异常: {e}")
                    fail += 1
                    break
            time.sleep(random.uniform(*DELAY))
        browser.close()
    log(f"全量刷新完成：成功 {ok}，失败 {fail}")


if __name__ == "__main__":
    main()
