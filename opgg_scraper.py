# -*- coding: utf-8 -*-
"""ARAM 助手 - OP.GG 数据爬取模块

从 https://op.gg 爬取 ARAM 模式的英雄增幅装置（Augments）统计数据。

⚠️ 数据来源声明：
- 本模块爬取的数据版权归 OP.GG 及其数据提供者所有
- 仅在用户主动触发时爬取，控制请求频率，尽量减少对源站的影响
- 本项目与 OP.GG 无官方合作关系
"""

import os
import json
import time
import logging
import re
import requests

log = logging.getLogger("ARAM")

BASE_URL = "https://op.gg/zh-cn/lol/modes"
HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
    "Accept-Encoding": "gzip, deflate, br",
}
REQUEST_DELAY = 0.5  # 请求间隔（秒），避免给网站造成压力


def _get_proxies() -> dict | None:
    """自动检测系统代理设置。"""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            r"Software\Microsoft\Windows\CurrentVersion\Internet Settings") as key:
            enabled, _ = winreg.QueryValueEx(key, "ProxyEnable")
            if enabled:
                server, _ = winreg.QueryValueEx(key, "ProxyServer")
                proxy_url = f"http://{server}"
                return {"http": proxy_url, "https": proxy_url}
    except Exception:
        pass
    return None


def _fetch(url: str) -> requests.Response:
    """带代理和重试的 HTTP GET。"""
    proxies = _get_proxies()
    for attempt in range(3):
        try:
            resp = requests.get(url, headers=HEADERS, proxies=proxies, timeout=20)
            resp.raise_for_status()
            resp.encoding = "utf-8"
            return resp
        except requests.RequestException as e:
            if attempt < 2:
                log.warning(f"[OP.GG] 请求失败 (尝试 {attempt+1}/3): {e}")
                time.sleep(2)
            else:
                raise


# ==================== 英雄列表 ====================

def get_champion_list(mode: str = "aram-mayhem") -> list[dict]:
    """从 OP.GG 列表页获取所有英雄的 key、中文名、tier、rank。

    Returns:
        [{"key": "jinx", "name": "暴走萝莉", "champion_id": 222, "tier": 1, "rank": 1}, ...]
    """
    url = f"{BASE_URL}/{mode}"
    try:
        resp = _fetch(url)
    except requests.RequestException as e:
        log.error(f"[OP.GG] 获取英雄列表失败: {e}")
        return []

    html = resp.text
    decoded = html.replace('\\"', '"')

    champions = []
    for m in re.finditer(
        r'"key":"([^"]+)","name":"([^"]*)","image_url":"([^"]*)","champion_id":(\d+),'
        r'"id":\d+,"tier":(\d+),"rank":(\d+)',
        decoded
    ):
        key, name, image_url, cid, tier, rank = m.groups()
        champions.append({
            "key": key,
            "name": name,
            "champion_id": int(cid),
            "tier": int(tier),
            "rank": int(rank),
            "image_url": image_url,
        })

    # 去重（同一英雄可能在多个分组中出现）
    seen = set()
    unique = []
    for c in champions:
        if c["key"] not in seen:
            seen.add(c["key"])
            unique.append(c)

    log.info(f"[OP.GG] 获取到 {len(unique)} 个英雄")
    return unique


# ==================== 增幅装置数据 ====================

# 稀有度映射
_RARITY_MAP = {
    1: "白银",
    4: "黄金",
    8: "棱彩",
}


def scrape_champion_augments(champion_key: str, mode: str = "aram-mayhem") -> list[dict]:
    """爬取单个英雄的增幅装置推荐数据。

    Returns:
        [
            {
                "id": 1097,
                "name": "巫师式思考",
                "key": "ARAM_WitchfulThinking",
                "tier": 0,
                "performance": 76.84,   # 胜率表现 (%)
                "popular": 5.24,        # 选用率 (%)
                "rarity": 8,            # 稀有度数值
                "rarity_name": "棱彩",   # 稀有度中文
                "icon_url": "https://...",
            },
            ...
        ]
    """
    url = f"{BASE_URL}/{mode}/{champion_key}/augments"
    try:
        resp = _fetch(url)
    except requests.RequestException as e:
        log.warning(f"[OP.GG] 爬取 {champion_key} 增幅数据失败: {e}")
        return []

    html = resp.text
    decoded = html.replace('\\"', '"')

    augments = []
    for m in re.finditer(
        r'"id":(\d+),"tier":(\d+),"performance":([\d.]+),"popular":([\d.]+),'
        r'"name":"([^"]*?)","key":"([^"]*?)",'
        r'"largeIcon":"([^"]*?)"(?:,"smallIcon":"[^"]*?")?(?:,"rarity":(\d+))?',
        decoded
    ):
        aug_id, tier, perf, popular, name, key, icon, rarity = m.groups()
        rarity_int = int(rarity) if rarity else 0
        augments.append({
            "id": int(aug_id),
            "name": name,
            "key": key,
            "tier": int(tier),
            "performance": float(perf),
            "popular": float(popular),
            "rarity": rarity_int,
            "rarity_name": _RARITY_MAP.get(rarity_int, "未知"),
            "icon_url": icon,
        })

    log.info(f"[OP.GG] {champion_key}: 获取到 {len(augments)} 个增幅装置")
    return augments


def scrape_champion_runes(champion_key: str, mode: str = "aram") -> dict:
    """爬取英雄的传统符文配置（主系、副系、碎片）"""
    url = f"{BASE_URL}/{mode}/{champion_key}/build"
    try:
        resp = _fetch(url)
    except Exception as e:
        log.warning(f"[OP.GG] 爬取 {champion_key} 传统符文失败: {e}")
        return None
        
    unescaped = resp.text.encode('utf-8').decode('unicode_escape')
    start_idx = unescaped.find('"rune_pages"')
    if start_idx == -1:
        return None
        
    start = unescaped.find('[', start_idx)
    stack = 0
    end = start
    for i in range(start, len(unescaped)):
        if unescaped[i] == '[': stack += 1
        elif unescaped[i] == ']': stack -= 1
        if stack == 0:
            end = i + 1
            break
            
    runes_json = unescaped[start:end]
    try:
        runes_data = json.loads(runes_json)
        if not runes_data or not runes_data[0].get('builds'):
            return None
            
        best_build = runes_data[0]['builds'][0]
        
        def fix(s):
            if not isinstance(s, str): return s
            try: return s.encode('latin1').decode('utf-8')
            except: return s
            
        primary_style = fix(best_build['primary_perk_style']['name'])
        sub_style = fix(best_build['perk_sub_style']['name'])
        
        primary_runes = [fix(r['name']) for r in best_build['main_runes'][0] if r.get('isActive')]
        for tier in best_build['main_runes'][1:]:
            for r in tier:
                if r.get('isActive'):
                    primary_runes.append(fix(r['name']))
                    
        sub_runes = []
        for tier in best_build['sub_runes']:
            for r in tier:
                if r.get('isActive'):
                    sub_runes.append(fix(r['name']))
                    
        shards = []
        for tier in best_build.get('shards', []):
            for r in tier:
                if r.get('isActive'):
                    shards.append(fix(r['name']))
                    
        return {
            "primary_style": primary_style,
            "primary_runes": primary_runes,
            "sub_style": sub_style,
            "sub_runes": sub_runes,
            "shards": shards
        }
    except Exception as e:
        log.warning(f"[OP.GG] 解析 {champion_key} 传统符文失败: {e}")
        return None

# ==================== 全量爬取 ====================

def scrape_all_champions(cache_dir: str, mode: str = "aram-mayhem",
                         progress_callback=None) -> dict:
    """爬取所有英雄的增幅数据并保存到本地。

    Args:
        cache_dir: 缓存目录路径
        mode: 游戏模式 (如 "aram-mayhem", "aram")
        progress_callback: 可选的进度回调 fn(current, total, champion_name)

    Returns:
        完整的英雄数据字典
    """
    os.makedirs(cache_dir, exist_ok=True)

    # 获取英雄列表
    champion_list = get_champion_list(mode)
    if not champion_list:
        log.error("[OP.GG] 无法获取英雄列表")
        return {}

    all_data = {
        "meta": {
            "source": "https://op.gg",
            "mode": mode,
            "scraped_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "champion_count": len(champion_list),
        },
        "champion_list": champion_list,
        "champions": {},
    }

    total = len(champion_list)
    for i, champ in enumerate(champion_list):
        champ_key = champ["key"]
        champ_name = champ["name"]

        if progress_callback:
            progress_callback(i + 1, total, champ_name)

        log.info(f"[OP.GG] [{i+1}/{total}] 爬取 {champ_name} ({champ_key})...")

        augments = scrape_champion_augments(champ_key, mode)
        runes = scrape_champion_runes(champ_key, "aram")
        all_data["champions"][champ_key] = {
            "name": champ_name,
            "champion_id": champ["champion_id"],
            "tier": champ["tier"],
            "rank": champ["rank"],
            "augments": augments,
            "runes": runes,
        }

        # 控制请求频率
        if i < total - 1:
            time.sleep(REQUEST_DELAY)

    # 保存到文件
    cache_file = os.path.join(cache_dir, "opgg_data.json")
    with open(cache_file, "w", encoding="utf-8") as f:
        json.dump(all_data, f, ensure_ascii=False, indent=2)

    log.info(f"[OP.GG] ✅ 已缓存 {total} 个英雄的增幅数据到 {cache_file}")
    return all_data


if __name__ == "__main__":
    # 测试：爬取单个英雄
    logging.basicConfig(level=logging.DEBUG)
    print("=== 测试爬取金克丝增幅数据 ===")
    augments = scrape_champion_augments("jinx")
    print(f"找到 {len(augments)} 个增幅装置")
    for a in augments[:5]:
        print(f"\n  [{a['rarity_name']}] {a['name']} "
              f"(胜率: {a['performance']}%, 选用率: {a['popular']}%, tier: {a['tier']})")
