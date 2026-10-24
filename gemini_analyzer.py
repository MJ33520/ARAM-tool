# -*- coding: utf-8 -*-
"""ARAM 助手 - Gemini API 分析模块

分析模式：
1. 全局分析：加载界面截图 → 完整攻略（单次API调用，ApexLol数据直接注入）
2. 海克斯选择：海克斯界面截图 → 快速选择建议
3. 全局更新：根据已选海克斯更新全局攻略
"""

import json
import logging
import time as _time
import ssl
import concurrent.futures
from google import genai
from google.genai import types
from config import (
    GEMINI_API_KEY, GEMINI_MODEL, ANALYSIS_PROMPT,
    OPGG_ENABLED, OPGG_CACHE_DIR, LANGUAGE,
)

log = logging.getLogger("ARAM")

# 初始化客户端
client = genai.Client(api_key=GEMINI_API_KEY)

# ==================== SSL EOF / 超时 自动重试 ====================
MAX_RETRIES = 2       # 最多重试2次（共3次尝试）
RETRY_DELAY = 1.0     # 重试前等待秒数


def _is_retryable(exc: Exception) -> bool:
    """判断是否为可重试的瞬态网络错误（SSL EOF / 10054 ConnectionReset / 超时等）。"""
    if isinstance(exc, (ConnectionResetError, ConnectionRefusedError, concurrent.futures.TimeoutError, TimeoutError)):
        return True
    msg = str(exc).lower()
    retryable_keywords = [
        "unexpected_eof", "ssleoferror", "eof occurred",
        "10054", "forcibly closed", "connection reset",
        "remote host", "remotedisconnected", "connection reset by peer",
        "connecterror"
    ]
    return any(kw in msg for kw in retryable_keywords)


def _call_with_retry(*, model, contents, config, label="API", hard_timeout: float = None, max_retries: int = MAX_RETRIES):
    """带自动重试的 Gemini API 调用封装。
    
    支持两种重试触发：
    1. SSL EOF / 10054 网络重置等瞬态网络错误
    2. hard_timeout 硬超时（秒）— 超时则中断当前请求并重试
    """
    last_exc = None
    for attempt in range(1 + max_retries):
        try:
            if hard_timeout:
                # 用线程池实现硬超时
                with concurrent.futures.ThreadPoolExecutor(max_workers=1) as pool:
                    future = pool.submit(
                        client.models.generate_content,
                        model=model, contents=contents, config=config,
                    )
                    return future.result(timeout=hard_timeout)
            else:
                return client.models.generate_content(
                    model=model, contents=contents, config=config,
                )
        except Exception as e:
            if _is_retryable(e) and attempt < max_retries:
                last_exc = e
                if isinstance(e, (concurrent.futures.TimeoutError, TimeoutError)):
                    reason = "超时"
                elif "10054" in str(e) or "connection reset" in str(e).lower() or isinstance(e, ConnectionResetError):
                    reason = "网络重置 (10054)"
                else:
                    reason = "网络波动/SSL EOF"
                log.warning(f"[{label}] {reason} ({attempt+1}/{max_retries})，{RETRY_DELAY}s 后自动重试...")
                _time.sleep(RETRY_DELAY)
            else:
                raise
    raise last_exc  # 不应到达，保险兜底



def analyze_champion_quick_guide(champion_name: str) -> str:
    """开局前极速前瞻分析：终端输英雄名 → 数据驱动的海克斯+AI出装（纯文本，无需截图）。"""
    prefilled_augments = ""
    try:
        from lang import QUICK_GUIDE_PROMPTS
        log.info(f"[Gemini] 极速前瞻分析 ({champion_name})...")
        
        # ====== 数据驱动：直接从 ApexLol 硬抽符文方案 ======
        if OPGG_ENABLED:
            from opgg_data import extract_top_synergies
            prefilled_augments = extract_top_synergies(champion_name)
            if prefilled_augments:
                log.info(f"[ApexLol] 已从数据库直接提取符文方案 ({len(prefilled_augments)} 字符)")
        
        prompt = QUICK_GUIDE_PROMPTS.get(LANGUAGE, QUICK_GUIDE_PROMPTS["zh"]).format(
            champion_name=champion_name,
            prefilled_augments=prefilled_augments if prefilled_augments else "（无数据，请根据英雄特性自行推荐3套海克斯符文方案）"
        )

        import time
        t_start = time.time()
        response = _call_with_retry(
            model=GEMINI_MODEL,
            contents=[prompt],
            config=types.GenerateContentConfig(
                temperature=0.3,
            ),
            label="极速前瞻",
        )
        log.info(f"[Gemini] 极速前瞻分析完成 ({time.time()-t_start:.1f}s)")
        
        # 100% 防御幻觉：由代码直接拼接，绝不指望 AI "原样复述"
        final_output = ""
        if prefilled_augments:
            final_output += prefilled_augments + "\n\n---\n\n"
        final_output += response.text
        
        return final_output

    except Exception as e:
        log.error(f"❌ 极速前瞻 API 调用失败: {e}")
        if prefilled_augments:
            fallback = prefilled_augments + "\n\n---\n\n"
            fallback += f"⚠️ **网络提示**：连接 AI 服务器超时或被重置 (`{str(e)[:120]}`)。\n"
            fallback += "已为你自动降级显示 **OP.GG / ApexLol 真实海克斯胜率排行榜**。"
            return fallback
        import traceback
        trace = traceback.format_exc()
        error_msg = f"❌ 极速前瞻失败: {str(e)}\n\n{trace}"
        return error_msg


def analyze_lcu_rosters(rosters: dict, hextech_history: list[str] = None) -> str:
    """跳过截图，完全基于 LCU 获取的 10 人阵容进行极速全局全量分析。"""
    prefilled_augments = ""
    try:
        from lang import LCU_FULL_STRATEGY_PROMPTS
        
        my_champion = rosters.get("my_champion", "未知英雄")
        lcu_rosters = rosters.get("live_context", "")
        
        # ====== 数据驱动：直接从 ApexLol 硬抽该英雄的核心符文方案 ======
        if OPGG_ENABLED:
            from opgg_data import extract_top_synergies
            prefilled_augments = extract_top_synergies(my_champion)
            if prefilled_augments:
                log.info(f"[ApexLol] LCU分析已附加 {my_champion} 的海克斯数据 ({len(prefilled_augments)} 字符)")
                
        log.info(f"[Gemini] 纯数据级全局分析 ({my_champion})...")
        prompt = LCU_FULL_STRATEGY_PROMPTS.get(LANGUAGE, LCU_FULL_STRATEGY_PROMPTS["zh"]).format(
            my_champion=my_champion,
            lcu_rosters=lcu_rosters,
            prefilled_augments=prefilled_augments if prefilled_augments else "（无数据，请基于知识推荐3套最强海克斯符文方案）"
        )
        
        # 注入海克斯历史
        if hextech_history:
            history_str = "、".join(hextech_history)
            prompt = f"📜【本局已选海克斯符文历史】: {history_str}\n" + prompt
            log.info(f"[Gemini] 已注入海克斯历史 ({len(hextech_history)}个)")


        import time
        t_start = time.time()
        # 纯文本请求
        response = _call_with_retry(
            model=GEMINI_MODEL,
            contents=[prompt],
            config=types.GenerateContentConfig(
                temperature=0.4, # 兼顾稳定与战术变化
            ),
            label="纯文本全量分析",
        )
        log.info(f"[Gemini] 纯数据全量分析完成 ({time.time()-t_start:.1f}s)")
        
        # 与极速前瞻一样，强制将 Apexlol 数据拼在最前面
        final_output = ""
        if prefilled_augments:
            final_output += prefilled_augments + "\n\n---\n\n"
        final_output += response.text
        
        return final_output

    except Exception as e:
        log.error(f"❌ LCU 全量分析 API 调用失败: {e}")
        if prefilled_augments:
            fallback = prefilled_augments + "\n\n---\n\n"
            fallback += f"⚠️ **网络提示**：连接 AI 服务器超时或被重置 (`{str(e)[:120]}`)。\n"
            fallback += "已为你自动降级显示 **OP.GG / ApexLol 真实海克斯胜率排行榜**。"
            return fallback
        error_msg = f"❌ LCU 全量分析失败: {str(e)}"
        return error_msg





def _parse_ocr_names(raw_text: str) -> list[str]:
    """从 Gemini OCR 响应中解析 JSON 数组，容错处理。"""
    text = raw_text.strip()
    if text.startswith("`"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("`")]
        text = "\n".join(lines).strip()
    try:
        import json
        result = json.loads(text)
        if isinstance(result, list):
            return [str(n).strip() for n in result if n and str(n).strip()]
    except Exception:
        pass
    import re
    names = re.findall(r'["“”]([^"“”]{2,8})["“”]', text)
    return names

def _lookup_option_ratings(option_names: list[str], champion_name: str = None) -> str:
    """为已确认的海克斯选项查找评分信息，返回简洁的格式化文本。"""
    lines = []
    
    opgg_ratings = {}
    try:
        from opgg_data import _cache as opgg_cache, resolve_champion_id as opgg_resolve, _TIER_LABEL
        if opgg_cache and champion_name:
            champ_key = opgg_resolve(champion_name)
            if champ_key:
                champ_data = opgg_cache.get("champions", {}).get(champ_key, {})
                for aug in champ_data.get("augments", []):
                    aug_name = aug.get("name", "")
                    for opt in option_names:
                        if opt == aug_name or opt in aug_name or aug_name in opt:
                            tier_label = _TIER_LABEL.get(aug.get("tier", 99), "?")
                            opgg_ratings[opt] = f"OP.GG {tier_label}级"
                            break
    except Exception:
        pass

    apex_ratings = {}
    try:
        from apexlol_data import _cache as apex_cache, resolve_champion_id as apex_resolve, _fix_mojibake
        if apex_cache and champion_name:
            apex_id = apex_resolve(champion_name)
            if apex_id:
                champ_data = apex_cache.get("champions", {}).get(apex_id, {})
                for syn in champ_data.get("synergies", []):
                    hex_names = [_fix_mojibake(h) for h in syn.get("hex_names", [])]
                    tag = _fix_mojibake(syn.get("tag", ""))
                    rating = _fix_mojibake(syn.get("rating", "")).upper().replace("级", "").strip()
                    is_trap = "陷阱" in tag
                    for opt in option_names:
                        if opt in hex_names and opt not in apex_ratings:
                            if is_trap:
                                apex_ratings[opt] = f"⚠️陷阱（{tag}）"
                            else:
                                apex_ratings[opt] = f"ApexLol {rating}级方案"
    except Exception:
        pass

    desc_map = {}
    try:
        from apexlol_data import get_hextech_description
        for opt in option_names:
            desc = get_hextech_description(opt)
            if desc:
                desc_map[opt] = desc[:60]
    except Exception:
        pass

    for opt in option_names:
        rating_parts = []
        if opt in opgg_ratings:
            rating_parts.append(opgg_ratings[opt])
        if opt in apex_ratings:
            rating_parts.append(apex_ratings[opt])
        rating_str = " | ".join(rating_parts) if rating_parts else "无评分数据"
        
        desc = desc_map.get(opt, "")
        desc_str = f" — {desc}" if desc else ""
        lines.append(f"- **{opt}**：{rating_str}{desc_str}")

    return "\n".join(lines) if lines else "\n".join([f"- **{n}**：无数据" for n in option_names])

def analyze_hextech_choice(png_bytes: bytes, global_context: str,
                           hextech_history: list[str], champion_name: str = None) -> str:
    """海克斯选择分析（两阶段防幻觉版）：
    Stage 1：纯视觉 OCR — 只用截图提取 3 个选项名（不注入对照表，零干扰）
    Stage 2：确认选项后推荐 — 查表评分 + AI 推荐（仅基于已确认的选项）
    """
    try:
        from lang import HEXTECH_OCR_PROMPTS, HEXTECH_RECOMMEND_PROMPTS
        import time
        t_start = time.time()
        
        log.info(f"[Gemini] ⚡ 海克斯两阶段分析 (英雄: {champion_name})...")
        
        ocr_prompt = HEXTECH_OCR_PROMPTS.get(LANGUAGE, HEXTECH_OCR_PROMPTS["zh"])
        
        ocr_contents = [
            types.Part.from_bytes(data=png_bytes, mime_type="image/jpeg"),
            ocr_prompt,
        ]
        
        ocr_response = _call_with_retry(
            model=GEMINI_MODEL,
            contents=ocr_contents,
            config=types.GenerateContentConfig(temperature=0.1),
            label="海克斯OCR",
            hard_timeout=6.0,
            max_retries=1,
        )
        
        ocr_raw = ocr_response.text.strip()
        option_names = _parse_ocr_names(ocr_raw)
        t_ocr = time.time() - t_start
        
        log.info(f"[Stage1] OCR 结果 ({t_ocr:.1f}s): {option_names} (原始: {ocr_raw[:100]})")
        
        if not option_names:
            log.warning("[Stage1] ❌ 未检测到海克斯卡片，可能截图时海克斯弹窗已消失")
            return (
                "## ❌ 未检测到海克斯选项\n\n"
                "截图中没有识别到海克斯选择卡片。\n"
                "请确保在**海克斯选择弹窗出现时**再点击按钮。\n\n"
                "💡 提示：海克斯弹窗可能已经消失或尚未出现。"
            )
        
        history_str = "、".join(hextech_history) if hextech_history else "无"
        
        options_with_ratings = _lookup_option_ratings(option_names, champion_name)
        
        recommend_prompt = HEXTECH_RECOMMEND_PROMPTS.get(LANGUAGE, HEXTECH_RECOMMEND_PROMPTS["zh"]).format(
            options_with_ratings=options_with_ratings,
            hextech_history=history_str,
        )
        
        recommend_response = _call_with_retry(
            model=GEMINI_MODEL,
            contents=[recommend_prompt],
            config=types.GenerateContentConfig(temperature=0.2),
            label="海克斯推荐",
            hard_timeout=5.0,
            max_retries=1,
        )
        
        elapsed = time.time() - t_start
        log.info(f"[Stage2] 海克斯推荐完成 (总耗时: {elapsed:.1f}s)")
        
        return recommend_response.text

    except Exception as e:
        log.error(f"❌ 海克斯分析 API 调用失败: {e}")
        if 'options_with_ratings' in locals() and options_with_ratings:
            fallback = "## ⚡ 海克斯推荐（网络断连 - 本地查表降级版）\n\n"
            fallback += options_with_ratings + "\n\n---\n"
            fallback += f"⚠️ **网络提示**：连接 AI 服务器超时或被重置 (`{str(e)[:120]}`)。\n已为你自动降级展示本地真实胜率与陷阱标识。"
            return fallback
        return f"❌ 海克斯分析失败: {str(e)}"


def analyze_hextech_text(ocr_names: list[str], hextech_history: list[str],
                         champion_name: str = None) -> str:
    """纯文字海克斯分析：OCR 识别出的符文名 + ApexLol 数据 → AI 给建议（无截图，极速）。"""
    options_with_ratings = ""
    try:
        from lang import HEXTECH_TEXT_PROMPTS
        log.info(f"[Gemini] 纯文字海克斯分析 (英雄: {champion_name}, 选项: {ocr_names})...")

        history_str = "、".join(hextech_history) if hextech_history else "无"
        options_with_ratings = _lookup_option_ratings(ocr_names, champion_name)

        # 注入 ApexLol 数据
        prefilled_augments = ""
        if champion_name and OPGG_ENABLED:
            from opgg_data import extract_top_synergies
            prefilled_augments = extract_top_synergies(champion_name)

        options_text = "、".join(ocr_names)
        prompt = HEXTECH_TEXT_PROMPTS.get(LANGUAGE, HEXTECH_TEXT_PROMPTS["zh"]).format(
            hextech_history=history_str,
            options_text=options_text,
        )

        # 注入每个选项的真实效果描述（防止AI幻觉）
        effect_lines = []
        if OPGG_ENABLED:
            try:
                from apexlol_data import get_hextech_description
                for name in ocr_names:
                    desc = get_hextech_description(name)
                    if desc:
                        effect_lines.append(f"- 【{name}】: {desc}")
                    else:
                        effect_lines.append(f"- 【{name}】: (效果未知)")
            except Exception:
                pass

        api_contents = []
        if effect_lines:
            api_contents.append("📋【各候选选项的真实游戏机制/效果】（供参考）\n"
                                + "\n".join(effect_lines) + "\n")
        if prefilled_augments:
            api_contents.append(
                f"🚀【高胜率对照表】该英雄的强势海克斯如下：\n{prefilled_augments}\n\n"
            )
        api_contents.append(prompt)

        response = _call_with_retry(
            model=GEMINI_MODEL,
            contents=api_contents,
            config=types.GenerateContentConfig(temperature=0.2),
            label="海克斯文字",
            hard_timeout=5.0,  # 文字生成应该很快，防止卡死
            max_retries=1,
        )
        log.info("[Gemini] 纯文字海克斯分析完成")
        return response.text
    except Exception as e:
        log.error(f"❌ 纯文字海克斯分析 API 调用失败: {e}")
        if options_with_ratings:
            fallback = "## ⚡ 海克斯推荐（网络断连 - 本地查表降级版）\n\n"
            fallback += options_with_ratings + "\n\n---\n"
            fallback += f"⚠️ **网络提示**：连接 AI 服务器超时或被重置 (`{str(e)[:120]}`)。\n已为你自动降级展示本地真实胜率与陷阱标识。"
            return fallback
        return f"❌ 海克斯分析失败: {str(e)}"





if __name__ == "__main__":
    # 测试：用截图目录中最新的截图进行分析
    import os
    from config import SCREENSHOT_DIR

    files = sorted(
        [f for f in os.listdir(SCREENSHOT_DIR) if f.endswith(".png") or f.endswith(".jpg")],
        reverse=True,
    )

    if files:
        latest = os.path.join(SCREENSHOT_DIR, files[0])
        print(f"使用截图: {latest}")
        with open(latest, "rb") as f:
            data = f.read()
        result = analyze_screenshot(data)
        print("\n" + "=" * 60)
        print(result)
    else:
        print("截图目录为空，请先运行 screenshot.py 获取截图")
