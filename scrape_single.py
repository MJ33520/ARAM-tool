# -*- coding: utf-8 -*-
"""ApexLol 单英雄抓取（海斗 4.0 / 16.20+ 页面结构）

用法:
    python scrape_single.py Katarina            # 抓一个
    python scrape_single.py Katarina Jinx       # 依次抓多个（中间自动间隔，防 Cloudflare）

设计要点:
- 每张联动卡片只在自己的 .interaction-card-shell 内部取字段 → 不可能错位
- 每个英雄使用全新浏览器上下文（同一上下文连开第 2 页就会被 Cloudflare 拦）
- 遇到 Cloudflare 拦截页 → 不写缓存，返回 None（绝不用空数据覆盖好数据）
- 写缓存前重新读取文件 + 文件锁 + 原子替换，可与批量脚本/懒加载并发
"""
import sys
import io
import os
import json
import time
import random

PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
CACHE_FILE = os.path.join(PROJECT_DIR, "apexlol_cache", "apexlol_data.json")
LOCK_FILE = CACHE_FILE + ".lock"
BASE_URL = "https://apexlol.info/zh/champions/"
UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
      "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36")
SCHEMA = 4  # 海斗 4.0 数据结构版本


class CloudflareBlocked(Exception):
    pass


def get_proxy():
    """读取 Windows 系统代理（境外站点必须走代理）。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
            if winreg.QueryValueEx(key, "ProxyEnable")[0]:
                return "http://" + winreg.QueryValueEx(key, "ProxyServer")[0]
    except Exception:
        pass
    return None


# ---------------------------------------------------------------- 页面解析 JS
JS_EXTRACT = r"""
() => {
  const T = el => (el ? el.innerText.trim() : "");
  const body = document.body.innerText;

  // ---- 英雄基础信息 ----
  const h1 = document.querySelector("h1");
  const cn_title = T(h1);
  let cn_name = "";
  if (h1) {
    const lines = T(h1.parentElement).split("\n").map(s => s.trim()).filter(Boolean);
    const i = lines.indexOf(cn_title);
    if (i >= 0 && lines[i + 1] && lines[i + 1].length <= 12) cn_name = lines[i + 1];
  }
  const version = (body.match(/版本[:：]\s*([\d.]+)/) || [])[1] || "";
  const total_count = parseInt((body.match(/(\d+)\s*条联动/) || [])[1] || "0");
  let deprecated_count = 0;
  document.querySelectorAll("button").forEach(b => {
    const m = b.innerText.match(/已弃用联动\s*\+?\s*(\d+)/);
    if (m) deprecated_count = parseInt(m[1]);
  });

  // ---- 大乱斗专属改动（如：技能急速 +10 / 韧性 +20%）----
  const balance = [];
  const head = [...document.querySelectorAll("h2,h3")].find(h => h.innerText.includes("大乱斗专属改动"));
  if (head) {
    let sec = head.closest("section");
    if (!sec || sec.innerText.length > 1500 || sec.querySelector(".interaction-card-shell")) {
      sec = head;
      for (let k = 0; k < 6; k++) {
        const p = sec.parentElement;
        if (p && p.innerText.length < 800 && !p.querySelector(".interaction-card-shell")) sec = p; else break;
      }
    }
    const parts = sec.innerText.split("\n").map(s => s.trim()).filter(Boolean);
    const VAL = /^[+\-−]\s*\d+(\.\d+)?\s*%?$/;
    for (let k = 0; k < parts.length; k++) {
      const m = parts[k].match(/^(.*?[^\s+\-−])\s*([+\-−]\s*\d+(?:\.\d+)?\s*%?)$/);
      if (m && !VAL.test(parts[k])) {
        balance.push(m[1].trim() + " " + m[2].replace(/\s+/g, ""));          // 同行：技能急速+10
      } else if (k > 0 && VAL.test(parts[k]) && !VAL.test(parts[k - 1])) {
        balance.push(parts[k - 1] + " " + parts[k].replace(/\s+/g, ""));      // 分行：技能急速 / +10
      }
    }
  }

  // ---- 联动卡片（每个字段只在本卡片内取）----
  const synergies = [];
  document.querySelectorAll(".interaction-card-shell").forEach(card => {
    const hex_names = [], hex_tiers = [];
    card.querySelectorAll(".interaction-card-media a.interaction-card-entity").forEach(a => {
      const r = a.querySelector('[data-rich-type="hextech"]');
      const name = (r && r.getAttribute("data-rich-name")) || T(a).split("\n")[0];
      const tier = (T(a).match(/(白银|黄金|棱彩)阶/) || [])[0] || "未知阶";
      if (name) { hex_names.push(name); hex_tiers.push(tier); }
    });
    if (!hex_names.length) {  // 兜底：结构再变时仍能拿到名字
      card.querySelectorAll('[data-rich-type="hextech"]').forEach(r => {
        const n = r.getAttribute("data-rich-name");
        if (n && !hex_names.includes(n)) { hex_names.push(n); hex_tiers.push("未知阶"); }
      });
    }
    if (!hex_names.length) return;

    const rEl = card.querySelector('[data-rich-type="rating"]');
    const rating = rEl ? (rEl.getAttribute("data-rich-rating") || T(rEl).replace(/级|\s/g, "")) : "";

    let tag = "";
    if (rEl) {
      for (let s = rEl.nextElementSibling; s; s = s.nextElementSibling) {
        if (s.classList.contains("original-badge") || s.querySelector("button")) continue;
        const t = T(s);
        if (t) { tag = t; break; }
      }
    }
    const num = sel => { const b = card.querySelector(sel); return b ? (parseInt(T(b).replace(/\D/g, "")) || 0) : 0; };

    let author = "";
    card.querySelectorAll("span").forEach(sp => {
      if (!author && T(sp) === "作者" && sp.nextElementSibling) author = T(sp.nextElementSibling);
    });

    // 出装：展开区是完整列表；预览区只是前几个的重复（旧版重复显示的根源）
    let itemEls = card.querySelectorAll('.interaction-item-island-expanded [data-rich-type="item"]');
    if (!itemEls.length) itemEls = card.querySelectorAll('[data-rich-type="item"]');
    const recommended_items = [];
    itemEls.forEach(it => {
      const n = it.getAttribute("data-rich-name") || (it.querySelector("img") || {}).alt || "";
      if (n && !recommended_items.includes(n)) recommended_items.push(n);
    });

    const badgeEl = card.querySelector('[data-rich-type="badge"]');
    synergies.push({
      hex_names, hex_tiers, rating, tag,
      is_original: !!card.querySelector(".original-badge"),
      likes: num('button[title="点赞"]'),
      doubts: num('button[title="存疑"]'),
      author,
      weekly_badge: T(badgeEl),
      analysis: T(card.querySelector(".interaction-note")),
      recommended_items,
      date: (T(card).match(/\d{4}年\d{1,2}月\d{1,2}日/) || [])[0] || "",
    });
  });

  return { cn_title, cn_name, version, total_count, deprecated_count, balance, synergies };
}
"""


def _is_blocked(page) -> bool:
    title = (page.title() or "").lower()
    if "attention required" in title or "just a moment" in title:
        return True
    try:
        return "you have been blocked" in page.locator("body").inner_text()[:600].lower()
    except Exception:
        return False


def fetch_champion(champ_id: str, browser) -> dict:
    """在全新上下文里打开英雄页并提取数据。被拦截时抛 CloudflareBlocked。"""
    ctx = browser.new_context(user_agent=UA, locale="zh-CN", viewport={"width": 1600, "height": 1000})
    try:
        page = ctx.new_page()
        page.goto(BASE_URL + champ_id, wait_until="domcontentloaded", timeout=40000)
        # Cloudflare 的 5 秒盾可能自动放行，最多等 12 秒
        for _ in range(6):
            page.wait_for_timeout(2000)
            if not _is_blocked(page):
                break
        if _is_blocked(page):
            raise CloudflareBlocked(champ_id)
        try:
            page.wait_for_selector(".interaction-card-shell", timeout=8000)
        except Exception:
            pass  # 有的英雄确实没有联动卡片
        # 滚到底，确保懒加载内容全部渲染
        for _ in range(4):
            page.mouse.wheel(0, 4000)
            page.wait_for_timeout(500)
        data = page.evaluate(JS_EXTRACT)
        data["schema"] = SCHEMA
        data["scraped_v4"] = True
        data["is_playwright_scraped"] = True
        data["scraped_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        return data
    finally:
        ctx.close()


# ---------------------------------------------------------------- 缓存读写
class _FileLock:
    def __init__(self, path, timeout=20):
        self.path, self.timeout = path, timeout

    def __enter__(self):
        t0 = time.time()
        while True:
            try:
                self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                return self
            except FileExistsError:
                # 超过 60 秒的锁视为残留
                try:
                    if time.time() - os.path.getmtime(self.path) > 60:
                        os.remove(self.path)
                        continue
                except OSError:
                    pass
                if time.time() - t0 > self.timeout:
                    raise TimeoutError("缓存文件锁等待超时")
                time.sleep(0.2)

    def __exit__(self, *a):
        os.close(self.fd)
        try:
            os.remove(self.path)
        except OSError:
            pass


def load_cache_file() -> dict:
    if os.path.exists(CACHE_FILE):
        with open(CACHE_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    return {"meta": {}, "champion_list": [], "champions": {}, "hextech_details": {}}


def save_champion(champ_id: str, data: dict, champion_list: list = None):
    """只更新一个英雄（重新读文件后合并），原子写回。"""
    os.makedirs(os.path.dirname(CACHE_FILE), exist_ok=True)
    with _FileLock(LOCK_FILE):
        cache = load_cache_file()
        old = cache.setdefault("champions", {}).get(champ_id, {})
        if not data.get("cn_title"):
            data["cn_title"] = old.get("cn_title", champ_id)
        cache["champions"][champ_id] = data
        if champion_list:
            cache["champion_list"] = champion_list
        elif not any(c.get("id") == champ_id for c in cache.setdefault("champion_list", [])):
            cache["champion_list"].append({"id": champ_id, "cn_title": data.get("cn_title", champ_id)})
        meta = cache.setdefault("meta", {})
        meta["source"] = "https://apexlol.info"
        meta["schema"] = SCHEMA
        if data.get("version"):
            meta["version"] = data["version"]
        meta["updated_at"] = time.strftime("%Y-%m-%d %H:%M:%S")
        meta["champion_count"] = len(cache["champions"])
        tmp = CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CACHE_FILE)


def save_champion_list(champion_list: list):
    with _FileLock(LOCK_FILE):
        cache = load_cache_file()
        cache["champion_list"] = champion_list
        tmp = CACHE_FILE + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, indent=2)
        os.replace(tmp, CACHE_FILE)


def launch_browser(p):
    px = get_proxy()
    return p.chromium.launch(headless=True, proxy={"server": px} if px else None)


# ---------------------------------------------------------------- CLI
def main():
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    ids = sys.argv[1:]
    if not ids:
        print("用法: python scrape_single.py <ChampionID> [ChampionID ...]")
        sys.exit(1)

    from playwright.sync_api import sync_playwright
    failed = 0
    with sync_playwright() as p:
        browser = launch_browser(p)
        for i, cid in enumerate(ids):
            if i > 0:
                wait = random.uniform(25, 45)
                print(f"  …间隔 {wait:.0f}s 防止 Cloudflare 拦截")
                time.sleep(wait)
            try:
                data = fetch_champion(cid, browser)
                if not data["synergies"] and data["total_count"] > 0:
                    print(f"  [警告] {cid} 页面显示 {data['total_count']} 条联动但未解析到卡片，未写入缓存")
                    failed += 1
                    continue
                save_champion(cid, data)
                print(f"  [成功] {data['cn_title']}({cid}) v{data['version']}: "
                      f"{len(data['synergies'])} 条有效联动 (总 {data['total_count']}，弃用 {data['deprecated_count']})，"
                      f"平衡改动 {data['balance']}")
            except CloudflareBlocked:
                print(f"  [拦截] {cid} 遭遇 Cloudflare，未写入缓存")
                failed += 1
            except Exception as e:
                print(f"  [异常] {cid}: {e}")
                failed += 1
        browser.close()
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
