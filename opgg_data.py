# -*- coding: utf-8 -*-
"""ARAM 助手 - OP.GG 数据查询模块

管理本地缓存的 op.gg 数据，提供英雄增幅信息查询。
并且从已修复的 ApexLol 缓存中抓取非陷阱的高评级联动海克斯，混合输出。
"""

import os
import json
import time
import logging

log = logging.getLogger("ARAM")

# ==================== 英雄名称映射 ====================
CHAMPION_ALIASES = {
    # ===== A =====
    "阿卡丽": "akali", "阿克尚": "akshan", "阿利斯塔": "alistar", "阿木木": "amumu",
    "阿尼维亚": "anivia", "冰鸟": "anivia", "安妮": "annie", "火女": "annie",
    "阿菲利奥斯": "aphelios", "艾瑞莉娅": "irelia",
    "艾希": "ashe", "寒冰": "ashe", "寒冰射手": "ashe",
    "奥恩": "ornn", "奥拉夫": "olaf", "奥瑞利安索尔": "aurelionsol",
    "奥莉安娜": "orianna", "阿兹尔": "azir", "艾克": "ekko", "安贝萨": "ambessa",
    "艾翁": "ivern", "阿狸": "ahri", "狐狸": "ahri",
    "哭哭": "amumu",
    # ===== B =====
    "巴德": "bard", "贝尔维斯": "belveth", "布兰德": "brand", "布隆": "braum",
    "布里茨": "blitzcrank", "波比": "poppy", "豹女": "nidalee",
    "盲僧": "leesin", "暴走萝莉": "jinx",
    # ===== C =====
    "铸星龙王": "aurelionsol",
    # ===== D =====
    "大嘴": "kogmaw", "大头": "heimerdinger", "大树": "maokai",
    "刀妹": "irelia", "德莱厄斯": "darius", "德莱文": "draven",
    "迪亚娜": "diana", "黛安娜": "diana",
    # ===== E =====
    "厄斐琉斯": "aphelios", "俄洛伊": "illaoi",
    "厄运小姐": "missfortune",
    # ===== F =====
    "菲奥娜": "fiora", "菲兹": "fizz", "费德提克": "fiddlesticks",
    "弗拉基米尔": "vladimir", "弗雷尔卓德之心": "braum",
    # ===== G =====
    "甘普朗克": "gangplank", "船长": "gangplank", "橘子": "gangplank",
    "盖伦": "garen", "格雷福斯": "graves", "格温": "gwen",
    "古拉加斯": "gragas", "纳尔": "gnar",
    "加里奥": "galio",
    # ===== H =====
    "赫卡里姆": "hecarim", "黑默丁格": "heimerdinger",
    # ===== J =====
    "贾克斯": "jax", "武器大师": "jax", "武器": "jax",
    "嘉文四世": "jarvaniv", "嘉文": "jarvaniv", "皇子": "jarvaniv",
    "杰斯": "jayce", "劫": "zed", "疾风剑豪": "yasuo",
    "金克丝": "jinx", "金克斯": "jinx",
    "烬": "jhin", "锦鲤": "nami",
    "机器人": "blitzcrank",
    "酒桶": "gragas", "剑姬": "fiora", "剑魔": "aatrox",
    # ===== K =====
    "卡尔玛": "karma", "卡莎": "kaisa", "卡萨丁": "kassadin",
    "卡特琳娜": "katarina", "卡特": "katarina", "女刀": "katarina",
    "卡西奥佩娅": "cassiopeia", "蛇女": "cassiopeia",
    "卡蜜尔": "camille", "青钢影": "camille",
    "凯南": "kennen", "凯尔": "kayle", "凯隐": "kayn", "凯特琳": "caitlyn",
    "科加斯": "chogath", "克烈": "kled", "奎因": "quinn", "克格莫": "kogmaw",
    "寇格": "kogmaw", "凯特灵": "caitlyn",
    "卡兹克": "khazix", "螳螂": "khazix",
    # ===== L =====
    "拉克丝": "lux", "拉莫斯": "rammus", "兰博": "rumble", "乐芙兰": "leblanc",
    "雷克塞": "reksai", "雷克顿": "renekton", "雷恩加尔": "rengar", "李青": "leesin",
    "莉莉娅": "lillia", "丽桑卓": "lissandra", "露露": "lulu", "璐璐": "lulu",
    "龙女": "shyvana", "龙王": "aurelionsol", "洛": "rakan", "卢锡安": "lucian",
    "卢安": "lucian",
    # ===== M =====
    "玛尔扎哈": "malzahar", "马尔扎哈": "malzahar",
    "冒险家": "ezreal", "美杜莎": "cassiopeia",
    "梦魇": "nocturne", "蒙多": "drmundo", "蒙多医生": "drmundo",
    "魔腾": "nocturne", "莫甘娜": "morgana", "莫德凯撒": "mordekaiser", "铁铠冥魂": "mordekaiser",
    "墨菲特": "malphite", "沐恩": "milio", "微光": "milio",
    "男枪": "graves", "猫咪": "yuumi", "木木": "amumu",
    # ===== N =====
    "内瑟斯": "nasus", "娜美": "nami", "奈德丽": "nidalee",
    "妮蔻": "neeko", "诺克萨斯之手": "darius", "诺手": "darius", "小手": "darius",
    "努努": "nunu", "女枪": "missfortune", "奶妈": "soraka",
    "鸟人": "quinn",
    # ===== O =====
    "欧拉夫": "olaf",
    # ===== P =====
    "派克": "pyke", "潘森": "pantheon", "泡芙": "lulu", "皮城女警": "caitlyn",
    "琴女": "sona", "爬行者": "kogmaw", "螃蟹": "urgot",
    # ===== Q =====
    "奇亚娜": "qiyana", "琪亚娜": "qiyana", "千珏": "kindred",
    "球女": "orianna", "曲奇": "zac",
    # ===== R =====
    "瑞兹": "ryze", "瑞文": "riven", "锐雯": "riven", "芮尔": "rell",
    "人马": "hecarim", "瑞尔": "rell",
    # ===== S =====
    "赛恩": "sion", "塞恩": "sion", "赛拉斯": "sylas", "赛娜": "senna", "塞拉芬妮": "seraphine",
    "萨勒芬妮": "seraphine", "塞特": "sett", "沙漠皇帝": "azir",
    "莎弥拉": "samira",
    "慎": "shen", "石头人": "malphite", "狮子狗": "rengar",
    "斯卡纳": "skarner", "斯维因": "swain", "乌鸦": "swain", "索拉卡": "soraka", "孙悟空": "monkeyking",
    "松果": "ivern", "索恩": "sion", "日女": "leona", "曙光": "leona", "死歌": "karthus",
    "星妈": "soraka", "瞎子": "leesin", "瞎": "leesin",
    "深海泰坦": "nautilus",
    "时光老人": "zilean", "时光": "zilean",
    "稻草人": "fiddlesticks",
    # ===== T =====
    "塔里克": "taric", "塔姆": "tahmkench", "塔莉垭": "taliyah",
    "泰达米尔": "tryndamere", "泰坦": "nautilus",
    "探险家": "ezreal", "提莫": "teemo", "铁男": "mordekaiser",
    "图奇": "twitch", "崔斯特": "twistedfate", "崔丝塔娜": "tristana",
    "特朗德尔": "trundle", "陶器": "galio",
    # ===== V/W =====
    "薇古丝": "vex", "薇": "vi", "维克托": "viktor", "维克兹": "velkoz",
    "维嘉": "veigar", "小法": "veigar", "小法师": "veigar",
    "韦鲁斯": "varus", "蔚": "vi", "沃里克": "warwick",
    "乌迪尔": "udyr",
    "沃利贝尔": "volibear", "狗熊": "volibear",
    "薇恩": "vayne", "暗夜猎手": "vayne",
    # ===== X =====
    "霞": "xayah", "希维尔": "sivir", "辛吉德": "singed",
    "辛德拉": "syndra", "锤石": "thresh", "希瓦娜": "shyvana",
    "瑟庄妮": "sejuani", "虚空之女": "kaisa",
    "猩红收割者": "vladimir", "吸血鬼": "vladimir",
    "小鱼": "fizz", "小鱼人": "fizz", "小炮": "tristana",
    # ===== Y =====
    "亚索": "yasuo", "快乐风男": "yasuo", "亚托克斯": "aatrox",
    "伊芙琳": "evelynn", "寡妇": "evelynn",
    "伊泽瑞尔": "ezreal",
    "易": "masteryi", "易大师": "masteryi", "剑圣": "masteryi",
    "永恩": "yone", "约里克": "yorick", "尤米": "yuumi",
    "悠米": "yuumi", "瑶": "lillia", "影流之主": "zed",
    # ===== Z =====
    "扎克": "zac", "泽拉斯": "xerath",
    "赵信": "xinzhao", "蜘蛛女皇": "elise", "蜘蛛": "elise", "猪妹": "sejuani",
    "炸弹人": "ziggs",
    "祖安怒兽": "warwick",
    "艾翠丝": "elise", "伊莉丝": "elise",
    "佐拉": "zyra", "婕拉": "zyra", "佐伊": "zoe",
    "老鼠": "twitch", "猴子": "monkeyking", "蛮王": "tryndamere",
    "狗头": "nasus", "牛头": "alistar",
    # ===== 新英雄 =====
    "不破之誓": "yunara", "芸阿娜": "yunara", "云阿娜": "yunara",
    "极光": "aurora", "奥罗拉": "aurora", "欧若拉": "aurora", "双界灵兔": "aurora",
    "斯莫德": "smolder", "小龙": "smolder",
    # ===== 英文简称 =====
    "EZ": "ezreal", "ez": "ezreal", "VN": "vayne", "vn": "vayne",
    "TF": "twistedfate", "tf": "twistedfate",
    "MF": "missfortune", "mf": "missfortune",
    # ===== PascalCase 兼容 =====
    "Akali": "akali", "Ahri": "ahri", "Jinx": "jinx", "Katarina": "katarina",
    "Lux": "lux", "Yasuo": "yasuo", "Yone": "yone", "Ezreal": "ezreal",
    "MasterYi": "masteryi", "LeeSin": "leesin", "MissFortune": "missfortune",
    "TwistedFate": "twistedfate", "DrMundo": "drmundo", "JarvanIV": "jarvaniv",
    "AurelionSol": "aurelionsol", "TahmKench": "tahmkench", "KogMaw": "kogmaw",
    "XinZhao": "xinzhao", "MonkeyKing": "monkeyking", "RekSai": "reksai",
    "VelKoz": "velkoz",
}

_cache = None
_name_to_key = None


def _build_name_map(data: dict) -> dict:
    name_map = {}
    champions = data.get("champions", {})
    for champ_key, champ_data in champions.items():
        name_map[champ_key] = champ_key
        name_map[champ_key.lower()] = champ_key
        cn_name = champ_data.get("name", "")
        if cn_name:
            name_map[cn_name] = champ_key
    return name_map


def load_cache(cache_dir: str) -> dict:
    global _cache, _name_to_key
    cache_file = os.path.join(cache_dir, "opgg_data.json")

    if not os.path.exists(cache_file):
        log.warning(f"[OP.GG] 缓存文件不存在: {cache_file}")
        return {}

    try:
        with open(cache_file, "r", encoding="utf-8") as f:
            _cache = json.load(f)
        _name_to_key = _build_name_map(_cache)
        champion_count = len(_cache.get("champions", {}))
        log.info(f"[OP.GG] 缓存加载成功: {champion_count} 个英雄")
        return _cache
    except Exception as e:
        log.error(f"[OP.GG] 缓存加载失败: {e}")
        return {}


def is_cache_valid(cache_dir: str, ttl_days: int = 3) -> bool:
    cache_file = os.path.join(cache_dir, "opgg_data.json")
    try:
        if not os.path.exists(cache_file):
            return False
        mtime = os.path.getmtime(cache_file)
        age_days = (time.time() - mtime) / 86400
        return age_days < ttl_days
    except Exception:
        return False


def resolve_champion_id(name: str) -> str | None:
    global _name_to_key

    if name in CHAMPION_ALIASES:
        key = CHAMPION_ALIASES[name]
        if key:
            return key

    lower = name.lower()
    if lower in CHAMPION_ALIASES:
        key = CHAMPION_ALIASES[lower]
        if key:
            return key

    if _name_to_key is None:
        return None

    if name in _name_to_key:
        return _name_to_key[name]
    if lower in _name_to_key:
        return _name_to_key[lower]

    for key, champ_key in _name_to_key.items():
        if name in key or key in name:
            log.debug(f"[OP.GG] 模糊匹配: {name} -> {champ_key} (via {key})")
            return champ_key

    log.warning(f"[OP.GG] 英雄名解析失败: {name}")
    return None


# ==================== 增幅推荐格式化 ====================
_TIER_LABEL = {0: "S+", 1: "S", 2: "A", 3: "B", 4: "C", 5: "D"}
_RARITY_ICON = {"棱彩": "💎", "黄金": "🥇", "白银": "🥈", "未知": "⚪"}


_active_hextech_set = None

def get_active_hextech_set() -> set[str]:
    """读取 4.0 官方活跃海克斯强化集合，严格剔除已删除/下架的增幅。"""
    global _active_hextech_set
    if _active_hextech_set is not None:
        return _active_hextech_set
    try:
        from config import OPGG_CACHE_DIR
        path = os.path.join(os.path.dirname(OPGG_CACHE_DIR), "apexlol_cache", "active_hextechs.json")
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                _active_hextech_set = set(json.load(f).keys())
                return _active_hextech_set
    except Exception:
        pass
    _active_hextech_set = set()
    return _active_hextech_set


def extract_top_synergies(champion_name: str, top_n: int = 8) -> str:
    """混合数据源推荐：
    1. 从 ApexLol 缓存中取分级最高的前 3 个联动方案（排除包含“陷阱”标签的方案）
    2. 从 OP.GG 缓存中取全部增幅，按排名（用 → 隔开）合并写到同一段中。
    """
    global _cache
    sections = []
    active_set = get_active_hextech_set()

    # ========== 第一部分：ApexLol 评级最高的前 3 个联动方案 ==========
    try:
        from apexlol_data import (
            load_cache as apex_load, resolve_champion_id as apex_resolve,
            _fix_mojibake, _parse_rating_key
        )
        import apexlol_data

        apex_cache = apexlol_data._cache
        if not apex_cache:
            try:
                from config import OPGG_CACHE_DIR
                apex_dir = os.path.join(os.path.dirname(OPGG_CACHE_DIR), "apexlol_cache")
                if os.path.exists(os.path.join(apex_dir, "apexlol_data.json")):
                    apex_load(apex_dir)
                    apex_cache = apexlol_data._cache
            except Exception:
                pass

        if apex_cache:
            apex_id = apex_resolve(champion_name)
            if apex_id:
                champ_data_apex = apex_cache.get("champions", {}).get(apex_id)
                # 没有海斗4.0数据（scraped_v4）的英雄，后台单独抓取一次
                if champ_data_apex is not None and not champ_data_apex.get("scraped_v4"):
                    import opgg_data
                    # 全局去重，避免重复触发后台进程
                    if not hasattr(opgg_data, '_scraping_ids'):
                        opgg_data._scraping_ids = set()
                    if apex_id not in opgg_data._scraping_ids:
                        opgg_data._scraping_ids.add(apex_id)
                        import threading, subprocess, sys
                        def _lazy_bg():
                            try:
                                log.info(f"[LazyScrape] 启动后台线程异步爬取 {apex_id} 以修复对齐...")
                                script_path = os.path.join(os.path.dirname(__file__), "scrape_single.py")
                                res = subprocess.run([sys.executable, script_path, apex_id],
                                                     capture_output=True, encoding="utf-8", timeout=120)
                                if res.returncode == 0:
                                    log.info(f"[LazyScrape] {apex_id} 异步对齐更新完成！")
                                    # 重新热载入内存
                                    from config import OPGG_CACHE_DIR
                                    apex_dir = os.path.join(os.path.dirname(OPGG_CACHE_DIR), "apexlol_cache")
                                    apex_load(apex_dir)
                                else:
                                    log.warning(f"[LazyScrape] {apex_id} 爬取失败: {res.stderr}")
                            except Exception as e_lazy:
                                log.error(f"[LazyScrape] 异步执行异常: {e_lazy}")
                            finally:
                                opgg_data._scraping_ids.discard(apex_id)
                        threading.Thread(target=_lazy_bg, daemon=True).start()

                if champ_data_apex and champ_data_apex.get("synergies"):
                    cn_title = _fix_mojibake(champ_data_apex.get("cn_title", apex_id))
                    synergies = champ_data_apex["synergies"]

                    # 过滤：排除包含“陷阱”标签的方案，以及包含已删除海克斯的方案
                    normals = []
                    for s in synergies:
                        tag = _fix_mojibake(s.get("tag", ""))
                        if "陷阱" in tag:
                            continue
                        hex_names = [_fix_mojibake(h) for h in s.get("hex_names", [])]
                        # 如果方案中含有已被4.0官方删除的海克斯，直接剔除
                        if active_set and any(h not in active_set for h in hex_names):
                            continue
                        normals.append(s)

                    # 按评分排序（SSS > SS > S > A > B > C > D），同级按点赞数（热度）降序
                    normals_sorted = sorted(
                        normals,
                        key=lambda s: (_parse_rating_key(s.get("rating", "")), -int(s.get("likes") or 0)))

                    if normals_sorted:
                        apex_lines = [
                            f"### 🎯 ApexLol 高分联动方案：{cn_title}（评级最高的前 3 个方案，排除陷阱）",
                            ""
                        ]
                        for syn in normals_sorted[:3]:
                            hex_names = [_fix_mojibake(h) for h in syn.get("hex_names", [])]
                            raw_rating = _fix_mojibake(syn.get("rating", "")).upper().replace("级", "").strip()
                            tiers = " / ".join([_fix_mojibake(t) for t in syn.get("hex_tiers", [])])
                            tag = _fix_mojibake(syn.get("tag", ""))
                            if syn.get("is_original"):
                                tag = f"{tag} · 原创" if tag else "原创"
                            analysis = _fix_mojibake(syn.get("analysis", ""))
                            hex_display = " + ".join(hex_names) if hex_names else "未知"
                            rec_items = list(dict.fromkeys(
                                _fix_mojibake(it) for it in syn.get("recommended_items", []) if it))
                            likes = syn.get("likes")
                            heat = f"  👍{likes}" if likes else ""

                            apex_lines.append(f"#### 🏆 【{raw_rating}级】 {f'({tiers})' if tiers else ''}{heat}")
                            apex_lines.append(f"- **核心组合**: {hex_display}")
                            if tag:
                                apex_lines.append(f"- **流派标签**: {tag}")
                            if rec_items:
                                apex_lines.append(f"- **搭配出装**: {' → '.join(rec_items)}")
                            if analysis:
                                apex_lines.append(f"- **机制解析**: {analysis}")
                            apex_lines.append("")

                        sections.append("\n".join(apex_lines))
    except Exception as e:
        log.debug(f"[混合数据] ApexLol 部分加载失败 (可忽略): {e}")

    # ========== 第二部分：OP.GG 增幅排行榜 ==========
    if _cache:
        champ_key = resolve_champion_id(champion_name)
        if champ_key:
            champ_data = _cache.get("champions", {}).get(champ_key)
            if champ_data and champ_data.get("augments"):
                cn_name = champ_data.get("name", champ_key)
                augments = champ_data["augments"]

                # 按 tier 升序, 同 tier 按 performance 降序
                sorted_augs = sorted(augments, key=lambda a: (a["tier"], -a["performance"]))

                # 严格过滤掉已下架/已删除海克斯（如暴击飞弹等）以及内部调试名
                if active_set:
                    sorted_augs = [a for a in sorted_augs if a.get("name") in active_set]
                else:
                    import re
                    sorted_augs = [a for a in sorted_augs if re.search(r"[\u4e00-\u9fff]", a.get("name", ""))]

                if sorted_augs:
                    # 仅保留纯增幅名称，用 → 隔开
                    aug_strs = [aug['name'] for aug in sorted_augs]
                    ranked_line = " → ".join(aug_strs)

                    opgg_section = (
                        f"### 📊 OP.GG 增幅排行：{cn_name}\n\n"
                        f"{ranked_line}"
                    )
                    sections.append(opgg_section)

            if champ_data and champ_data.get("runes"):
                runes = champ_data["runes"]
                runes_section = (
                    f"### 🔮 OP.GG 传统符文：{cn_name}\n\n"
                    f"- **主系 ({runes.get('primary_style', '')})**: {' → '.join(runes.get('primary_runes', []))}\n"
                    f"- **副系 ({runes.get('sub_style', '')})**: {' → '.join(runes.get('sub_runes', []))}\n"
                    f"- **碎片**: {' → '.join(runes.get('shards', []))}"
                )
                sections.append(runes_section)

    if not sections:
        return ""

    return "\n\n---\n\n".join(sections)


def lookup_champion(name: str) -> str:
    return extract_top_synergies(name)


def lookup_champions(names: list[str], highlight_mine: str = None) -> str:
    sections = []
    ordered = list(names)
    if highlight_mine and highlight_mine in ordered:
        ordered.remove(highlight_mine)
        ordered.insert(0, highlight_mine)

    for name in ordered:
        text = lookup_champion(name)
        if not text:
            continue
        if name == highlight_mine:
            text = f"⭐ [你的英雄] ⭐\n{text}"
        sections.append(text)

    if not sections:
        return ""

    header = (
        "=" * 60 + "\n"
        "📊 以下是来自统计数据的增幅装置推荐（已整合最佳联动与胜率排行）。\n"
        "请结合当前阵容做出最佳判断。\n"
        "=" * 60
    )
    return header + "\n\n" + "\n\n".join(sections)


def get_cache_info(cache_dir: str) -> dict:
    cache_file = os.path.join(cache_dir, "opgg_data.json")
    if not os.path.exists(cache_file):
        return {"exists": False}

    try:
        mtime = os.path.getmtime(cache_file)
        age_hours = (time.time() - mtime) / 3600
        size_mb = os.path.getsize(cache_file) / (1024 * 1024)

        with open(cache_file, "r", encoding="utf-8") as f:
            data = json.load(f)

        return {
            "exists": True,
            "age_hours": round(age_hours, 1),
            "size_mb": round(size_mb, 2),
            "champion_count": len(data.get("champions", {})),
            "scraped_at": data.get("meta", {}).get("scraped_at", "unknown"),
        }
    except Exception:
        return {"exists": False}


def get_hextech_description(hextech_name: str) -> str:
    global _cache
    if not _cache:
        return ""

    for champ_key, champ_data in _cache.get("champions", {}).items():
        for aug in champ_data.get("augments", []):
            if aug["name"] == hextech_name:
                tier_label = _TIER_LABEL.get(aug["tier"], f"T{aug['tier']}")
                return (f"[{tier_label}级] 表现分: {aug['performance']:.1f}, "
                        f"选用率: {aug['popular']:.1f}%, "
                        f"稀有度: {aug['rarity_name']}")
    return ""


# ==================== OCR 本地增幅快速推荐 ====================
_ocr_engine = None


def _get_ocr():
    global _ocr_engine
    if _ocr_engine is None:
        from rapidocr_onnxruntime import RapidOCR
        _ocr_engine = RapidOCR()
    return _ocr_engine


def _fuzzy_match_augment(ocr_text: str, valid_names: list[str]) -> str | None:
    import difflib
    ocr_text = ocr_text.strip()
    if not ocr_text or len(ocr_text) < 2:
        return None

    blacklist = ['刷新', '重随', '重新', '选择', '技能', '攻击', '伤害', '护甲',
                 '魔抗', '生命', '回复', '确认', '取消', '物理', '魔法', '综合']
    if ocr_text in blacklist:
        return None

    for name in valid_names:
        if ocr_text == name:
            return name

    for name in valid_names:
        if name in ocr_text or ocr_text in name:
            if len(ocr_text) >= 2 and abs(len(name) - len(ocr_text)) <= 2:
                return name

    best_match = None
    best_score = 0
    for name in valid_names:
        r = difflib.SequenceMatcher(None, ocr_text, name).ratio()
        if r > best_score:
            best_score = r
            best_match = name

    threshold = 0.8 if len(ocr_text) <= 3 else (0.65 if len(ocr_text) <= 5 else 0.55)
    if best_score >= threshold:
        return best_match
    return None


def ocr_hextech_names(image_path: str, champion_name: str = None) -> list[str] | None:
    global _cache
    if not _cache:
        return None

    active_set = get_active_hextech_set()
    if active_set:
        all_augment_names = list(active_set)
    else:
        all_augment_names = []
        for cid, cdata in _cache.get("champions", {}).items():
            for aug in cdata.get("augments", []):
                name = aug.get("name", "")
                if name and name not in all_augment_names:
                    all_augment_names.append(name)

    if not all_augment_names:
        return None

    try:
        import cv2
        img = cv2.imread(image_path)
        ocr = _get_ocr()
        if img is not None:
            H, W = img.shape[:2]
            crop_img = img[int(H * 0.40):int(H * 0.60), int(W * 0.15):int(W * 0.85)]
            result, _ = ocr(crop_img)
        else:
            result, _ = ocr(image_path)

        if not result:
            return None
    except Exception as e:
        log.error(f"[OCR] 引擎异常: {e}")
        return None

    matched = []
    for bbox, text, confidence in result:
        if confidence < 0.4 or len(text) > 8:
            continue
        name = _fuzzy_match_augment(text, all_augment_names)
        if name and name not in matched:
            matched.append(name)
    return matched


def ocr_hextech_recommend(image_path: str, champion_name: str,
                          hextech_history: list[str] = None) -> str | None:
    global _cache
    if not _cache:
        return None

    champ_key = resolve_champion_id(champion_name)
    if not champ_key:
        return None

    champ_data = _cache.get("champions", {}).get(champ_key)
    if not champ_data or not champ_data.get("augments"):
        return None

    active_set = get_active_hextech_set()
    if active_set:
        all_augment_names = list(active_set)
    else:
        all_augment_names = []
        for cid, cdata in _cache.get("champions", {}).items():
            for aug in cdata.get("augments", []):
                name = aug.get("name", "")
                if name and name not in all_augment_names:
                    all_augment_names.append(name)

    try:
        ocr = _get_ocr()
        result, _ = ocr(image_path)
        if not result:
            return None
    except Exception as e:
        return None

    matched_augments = []
    for bbox, text, confidence in result:
        if confidence < 0.7 or len(text) > 8:
            continue
        matched = _fuzzy_match_augment(text, all_augment_names)
        if matched and matched not in matched_augments:
            matched_augments.append(matched)

    if not matched_augments:
        return None

    cn_name = champ_data.get("name", champ_key)
    history_str = "、".join(hextech_history) if hextech_history else "无"

    augment_info = []
    my_aug_map = {a["name"]: a for a in champ_data["augments"]}

    for aug_name in matched_augments:
        if aug_name in my_aug_map:
            aug = my_aug_map[aug_name]
            augment_info.append((aug_name, aug, True))
        else:
            for cid, cdata in _cache.get("champions", {}).items():
                for aug in cdata.get("augments", []):
                    if aug["name"] == aug_name:
                        augment_info.append((aug_name, aug, False))
                        break
                else:
                    continue
                break

    augment_info.sort(key=lambda x: (0 if x[2] else 1, x[1]["tier"], -x[1]["performance"]))

    lines = [f"## ⚡ 增幅推荐（{cn_name} - 本地极速版）"]
    lines.append(f"已选历史: {history_str}")
    lines.append("")

    if not augment_info:
        lines.append("⚠️ 识别到的增幅不在 OP.GG 数据库中，建议按直觉选择")
        return "\n".join(lines)

    top_name, top_aug, top_is_mine = augment_info[0]
    tier_label = _TIER_LABEL.get(top_aug["tier"], f"T{top_aug['tier']}")

    lines.append(f"### 🏆 推荐选择：【{top_name}】← 选这个")
    lines.append(f"- 评级: {tier_label}级 | 表现分: {top_aug['performance']:.1f}")
    lines.append(f"- 选用率: {top_aug['popular']:.1f}% | 稀有度: {top_aug['rarity_name']}")

    others = augment_info[1:]
    if others:
        lines.append("\n### 其他选项")
        for name, aug, is_mine in others:
            tl = _TIER_LABEL.get(aug["tier"], f"T{aug['tier']}")
            lines.append(f"- {name}: {tl}级 (表现分: {aug['performance']:.1f})")

    return "\n".join(lines)
