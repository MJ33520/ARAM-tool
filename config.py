# -*- coding: utf-8 -*-
"""ARAM 助手 - 配置文件"""

import os
import sys

# ==================== 语言配置 ====================
# "zh" = 中文 (Chinese)
# "en" = English
LANGUAGE = "zh"

# ==================== Gemini API 配置 ====================
# 从环境变量读取 API Key（必须设置）
# 从环境变量读取 API Key（必须设置）
raw_key = os.environ.get("GEMINI_API_KEY", "")
# 极限清除不可见字符 (BOM, 零宽字符, 各种引号和空白符)
GEMINI_API_KEY = raw_key.strip(' \t\n\r"\'“”\ufeff\u200b')

if not GEMINI_API_KEY:
    from lang import STRINGS
    s = STRINGS.get(LANGUAGE, STRINGS["zh"])
    print("\n" + "=" * 50)
    print("⚠️  未检测到有效的 Gemini API Key，AI 攻略功能不可用")
    print("   仍可使用：🔄 数据爬取 + ✏️ 纯数据查表模式")
    print(f"   配置方法: {s['api_key_method']}")
    print(f"   获取密钥: {s['api_key_url']}")
    print("=" * 50 + "\n")
    GEMINI_API_KEY = ""  # 不退出，允许纯数据模式运行

GEMINI_MODEL = "gemini-3.1-flash-lite-preview"

# ==================== 热键配置 ====================
TOGGLE_HOTKEY = "Ctrl+F12"    # 切换悬浮窗显示/隐藏（全局热键，游戏中可用）

# ==================== UI 配置 ====================
OVERLAY_BG_COLOR = "#1a1a2e"       # 悬浮窗背景色（深蓝黑）
OVERLAY_FG_COLOR = "#e0e0e0"       # 悬浮窗前景色（浅灰白）
OVERLAY_ACCENT_COLOR = "#00d4ff"   # 强调色（亮青色）
OVERLAY_TITLE_COLOR = "#ffd700"    # 标题色（金色）
OVERLAY_WIDTH = 520                # 悬浮窗宽度
OVERLAY_MAX_HEIGHT = 750           # 悬浮窗最大高度
OVERLAY_FONT_FAMILY = "Microsoft YaHei UI"  # 字体
OVERLAY_FONT_SIZE = 11             # 字体大小
OVERLAY_OPACITY = 0.92             # 窗口不透明度 (0.0 ~ 1.0)

# ==================== 截图配置 ====================
SCREENSHOT_DIR = os.path.join(os.path.dirname(__file__), "screenshots")
os.makedirs(SCREENSHOT_DIR, exist_ok=True)

# ==================== OP.GG 数据增强 ====================
OPGG_ENABLED = True                     # 是否启用 op.gg 数据增强
OPGG_MODE = "aram-mayhem"               # 默认游戏模式 (aram-mayhem / aram)
OPGG_CACHE_DIR = os.path.join(os.path.dirname(__file__), "opgg_cache")
OPGG_CACHE_TTL_DAYS = 30                # 缓存过期天数 (一个月刷新一次即可)
os.makedirs(OPGG_CACHE_DIR, exist_ok=True)

# ==================== Prompt 配置 ====================
from lang import STRINGS, PROMPTS

# 翻译函数
def T(key: str) -> str:
    """根据 LANGUAGE 获取对应语言文本。"""
    return STRINGS.get(LANGUAGE, STRINGS["zh"]).get(key, key)

ANALYSIS_PROMPT = PROMPTS.get(LANGUAGE, PROMPTS["zh"])
