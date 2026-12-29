"""Static game content: goods, recipes, actions, places, projects, badges, residents.

Numbers that designers tune live in balance.json; this module holds the
catalogue that defines *what exists*.  Everything here is plain data so the
API can publish it unchanged through /api/catalog.
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
WORLD_MAP = json.loads((ROOT / "shared" / "world-map.json").read_text(encoding="utf-8"))
PLACES: dict[str, dict] = WORLD_MAP["places"]
BUILDINGS: dict[str, dict] = {b["id"]: b for b in WORLD_MAP["buildings"]}
HOME_IDS: list[str] = [b["id"] for b in WORLD_MAP["buildings"] if b["kind"] == "home"]

ITEMS: dict[str, dict] = {
    "grain": {"name": "谷物", "buy": 2, "sell": 1, "icon": "🌾"},
    "bread": {"name": "面包", "buy": 4, "sell": 3, "icon": "🍞", "food": True},
    "wood": {"name": "木材", "buy": 5, "sell": 3, "icon": "🪵"},
    "fruit": {"name": "水果", "buy": 3, "sell": 2, "icon": "🍑", "food": True},
    "fish": {"name": "鲜鱼", "buy": 4, "sell": 2, "icon": "🐟", "food": True},
    "ore": {"name": "矿石", "buy": 8, "sell": 5, "icon": "🪨"},
    "herb": {"name": "草药", "buy": 6, "sell": 4, "icon": "🌿"},
    "vegetable": {"name": "蔬菜", "buy": 3, "sell": 2, "icon": "🥬", "food": True},
    "honey": {"name": "蜂蜜", "buy": 5, "sell": 3, "icon": "🍯", "food": True},
    "flax": {"name": "亚麻", "buy": 3, "sell": 2, "icon": "🌱"},
    "cloth": {"name": "布料", "buy": 9, "sell": 6, "icon": "🧵"},
    "furniture": {"name": "家具", "buy": 26, "sell": 18, "icon": "🪑"},
    "soup": {"name": "田园浓汤", "buy": 7, "sell": 5, "icon": "🍲", "food": True},
    "meal": {"name": "烤鱼餐", "buy": 9, "sell": 6, "icon": "🍱", "food": True},
    "tool": {"name": "工具", "buy": 15, "sell": 10, "icon": "🔨"},
    "spoiled": {"name": "变质食物", "buy": 1, "sell": 1, "icon": "🦠"},
}
PERISHABLES = frozenset({"fish", "soup", "meal", "vegetable", "fruit"})
GIFT_ITEMS = ("bread", "fruit", "vegetable", "fish", "honey", "soup", "meal")

INITIAL_MARKET = {
    "grain": 100, "bread": 100, "wood": 60, "fruit": 40, "fish": 30, "ore": 20, "herb": 25,
    "vegetable": 20, "honey": 10, "flax": 20, "cloth": 6, "furniture": 2, "soup": 4,
    "meal": 0, "tool": 0, "spoiled": 0,
}

RECIPES: dict[str, dict] = {
    "farm": {"inputs": {}, "outputs": {"grain": 3}},
    "harvest_veg": {"inputs": {}, "outputs": {"vegetable": 3}},
    "gather_honey": {"inputs": {}, "outputs": {"honey": 2}},
    "harvest_flax": {"inputs": {}, "outputs": {"flax": 3}},
    "gather": {"inputs": {}, "outputs": {"fruit": 2}},
    "fish": {"inputs": {}, "outputs": {"fish": 1}},
    "chop": {"inputs": {}, "outputs": {"wood": 3}},
    "mine": {"inputs": {}, "outputs": {"ore": 2}},
    "forage": {"inputs": {}, "outputs": {"herb": 2}},
    "craft": {"inputs": {}, "outputs": {"wood": 2}},
    "bake": {"inputs": {"grain": 2}, "outputs": {"bread": 3}},
    "weave": {"inputs": {"flax": 2}, "outputs": {"cloth": 1}},
    "assemble": {"inputs": {"wood": 3, "cloth": 1}, "outputs": {"furniture": 1}},
    "cook": {"inputs": {"vegetable": 2, "wood": 1}, "outputs": {"soup": 2}},
    "grill": {"inputs": {"fish": 1, "wood": 1}, "outputs": {"meal": 1}},
    "forge": {"inputs": {"ore": 2, "wood": 2}, "outputs": {"tool": 1}},
}
TOOL_BONUS = {"chop": {"wood": 2}, "mine": {"ore": 2}}
CONSUMABLES: dict[str, dict] = {
    "eat": {"inputs": {"bread": 1}, "hunger": 35, "energy": 0, "mood": 2},
    "eat_fruit": {"inputs": {"fruit": 1}, "hunger": 20, "energy": 0, "mood": 3},
    "eat_soup": {"inputs": {"soup": 1}, "hunger": 30, "energy": 6, "mood": 5},
    "eat_meal": {"inputs": {"meal": 1}, "hunger": 45, "energy": 8, "mood": 6},
    "brew": {"inputs": {"herb": 2}, "hunger": 0, "energy": 18, "mood": 2},
    "honey_tea": {"inputs": {"honey": 1, "herb": 1}, "hunger": 10, "energy": 24, "mood": 8},
    "picnic": {"inputs": {"fruit": 2}, "hunger": 30, "energy": 12, "mood": 10},
}
FOOD_ACTIONS = ("eat_meal", "eat_soup", "eat_fruit", "eat")  # preferred order when hungry

# category drives UI grouping, minds scoring and the twin's style profile.
ACTIONS: dict[str, dict] = {
    # production
    "farm": {"name": "收获谷物", "place": "farm", "energy": 9, "category": "production", "xp": 6},
    "harvest_veg": {"name": "采收蔬菜", "place": "garden", "energy": 8, "category": "production", "xp": 6},
    "gather_honey": {"name": "采集蜂蜜", "place": "apiary", "energy": 8, "category": "production", "xp": 6},
    "harvest_flax": {"name": "收割亚麻", "place": "flax_field", "energy": 8, "category": "production", "xp": 6},
    "gather": {"name": "采摘水果", "place": "orchard", "energy": 7, "category": "production", "xp": 5},
    "fish": {"name": "河边钓鱼", "place": "fishery", "energy": 8, "category": "production", "xp": 6},
    "chop": {"name": "砍伐木材", "place": "forest", "energy": 11, "category": "production", "xp": 8},
    "mine": {"name": "开采矿石", "place": "mine", "energy": 13, "category": "production", "xp": 10},
    "forage": {"name": "采集草药", "place": "herb_garden", "energy": 7, "category": "production", "xp": 5},
    "craft": {"name": "劈制木料", "place": "workshop", "energy": 10, "category": "production", "xp": 8},
    "bake": {"name": "烘焙面包", "place": "bakery", "energy": 6, "category": "production", "xp": 8},
    "weave": {"name": "织造布料", "place": "loom", "energy": 8, "category": "production", "xp": 9},
    "assemble": {"name": "制作家具", "place": "carpentry", "energy": 10, "category": "production", "xp": 12},
    "cook": {"name": "熬制田园浓汤", "place": "kitchen", "energy": 6, "category": "production", "xp": 8},
    "grill": {"name": "制作烤鱼餐", "place": "fishery", "energy": 4, "category": "production", "xp": 6},
    "forge": {"name": "打造工具", "place": "workshop", "energy": 8, "category": "production", "xp": 10},
    # food and drink
    "eat": {"name": "吃一份面包", "place": None, "energy": 0, "category": "food", "xp": 0},
    "eat_fruit": {"name": "吃一份水果", "place": None, "energy": 0, "category": "food", "xp": 0},
    "eat_soup": {"name": "喝一碗浓汤", "place": None, "energy": 0, "category": "food", "xp": 0},
    "eat_meal": {"name": "享用烤鱼餐", "place": None, "energy": 0, "category": "food", "xp": 0},
    "brew": {"name": "冲泡草药茶", "place": "herb_garden", "energy": 0, "category": "food", "xp": 2},
    "honey_tea": {"name": "品一壶蜂蜜茶", "place": "tea_house", "energy": 0, "category": "food", "xp": 3},
    "picnic": {"name": "营地野餐", "place": "meadow", "energy": 0, "category": "food", "xp": 3},
    # trade with the town merchant
    "buy": {"name": "向商行购买", "place": "market", "energy": 0, "category": "trade", "xp": 6},
    "sell": {"name": "卖给商行", "place": "market", "energy": 0, "category": "trade", "xp": 6},
    # civic
    "work": {"name": "承接公共工作", "place": "hall", "energy": 8, "category": "civic", "xp": 5},
    "deliver": {"name": "交付物资委托", "place": "depot", "energy": 2, "category": "civic", "xp": 12},
    "contribute": {"name": "捐建公共工程", "place": "hall", "energy": 0, "category": "civic", "xp": 5},
    "reinforce": {"name": "加固河堤", "place": "hall", "energy": 4, "category": "civic", "xp": 8},
    # home
    "rest": {"name": "回家睡觉", "place": "home", "energy": 0, "category": "rest", "xp": 0},
    "upgrade_home": {"name": "翻修住宅", "place": "home", "energy": 0, "category": "rest", "xp": 15},
    # social
    "talk": {"name": "邻里闲谈", "place": "plaza", "energy": 3, "category": "social", "xp": 6},
    "gift": {"name": "赠送食物", "place": "plaza", "energy": 0, "category": "social", "xp": 6},
    "visit": {"name": "串门", "place": "home", "energy": 0, "category": "social", "xp": 4},
    # leisure
    "stroll": {"name": "河边散步", "place": "meadow", "energy": 2, "category": "leisure", "xp": 2},
    "daydream": {"name": "看河水发呆", "place": "fishery", "energy": 0, "category": "leisure", "xp": 1},
    "play": {"name": "广场玩耍", "place": "plaza", "energy": 3, "category": "leisure", "xp": 2},
    "browse": {"name": "逛集市", "place": "market", "energy": 2, "category": "leisure", "xp": 2},
    "watch_opera": {"name": "戏台看戏", "place": "stage", "energy": 0, "category": "leisure", "xp": 3, "requires": "stage"},
    "boating": {"name": "乌篷泛舟", "place": "dock", "energy": 2, "category": "leisure", "xp": 3, "requires": "dock"},
    # movement only
    "go": {"name": "前往", "place": None, "energy": 0, "category": "move", "xp": 0},
    "home": {"name": "回家歇着", "place": "home", "energy": 0, "category": "move", "xp": 0},
}
for _kind, _recipe in RECIPES.items():
    ACTIONS[_kind]["recipe"] = _recipe
for _kind, _effect in CONSUMABLES.items():
    ACTIONS[_kind]["effect"] = _effect
LEISURE = tuple(k for k, a in ACTIONS.items() if a["category"] == "leisure")
QUANTITY_ACTIONS = ("buy", "sell", "contribute")
ITEM_ACTIONS = ("buy", "sell", "contribute", "deliver", "gift")
TARGET_ACTIONS = ("talk", "gift", "visit")

REQUESTS: dict[str, dict] = {
    "bread": {"name": "街坊早餐", "inputs": {"bread": 3}, "reward": 12},
    "vegetable": {"name": "厨房补给", "inputs": {"vegetable": 3}, "reward": 9},
    "honey": {"name": "茶舍备货", "inputs": {"honey": 2}, "reward": 10},
    "cloth": {"name": "街区布置", "inputs": {"cloth": 2}, "reward": 18},
    "furniture": {"name": "新居家具", "inputs": {"furniture": 1}, "reward": 22},
    "soup": {"name": "工坊午餐", "inputs": {"soup": 2}, "reward": 16},
}
DELIVERY_DAILY_LIMIT = 3

PROJECTS: dict[str, dict] = {
    "warehouse": {
        "name": "河畔共享仓库", "needs": {"wood": 40, "cash": 400},
        "effect": "全体居民基础背包容量增至60份",
    },
    "bridge_repair": {
        "name": "修缮石桥", "needs": {"wood": 30, "cash": 200},
        "effect": "涨水时石桥不再封闭",
    },
    "lantern_street": {
        "name": "灯笼街", "needs": {"wood": 10, "cloth": 6, "cash": 150},
        "effect": "夜间心情加成，可以举办灯会",
    },
    "stage": {
        "name": "水乡戏台", "needs": {"wood": 30, "cash": 250},
        "effect": "解锁“戏台看戏”消遣",
    },
    "dock": {
        "name": "乌篷码头", "needs": {"wood": 25, "cash": 180},
        "effect": "解锁“乌篷泛舟”消遣",
    },
}
PROJECT_ITEMS = ("wood", "cloth", "cash")

BADGES: list[dict] = [
    {"id": "grower", "name": "第一畦收成", "metric": "harvested", "target": 6, "description": "累计收获6份谷物"},
    {"id": "baker", "name": "面包出炉", "metric": "baked", "target": 6, "description": "累计烘焙6份面包"},
    {"id": "merchant", "name": "街坊生意", "metric": "trades", "target": 3, "description": "完成3笔买卖"},
    {"id": "neighbor", "name": "熟悉的面孔", "metric": "talks", "target": 2, "description": "完成2次邻里闲谈"},
    {"id": "builder", "name": "一起建小镇", "metric": "contributed", "target": 2, "description": "为公共工程捐建2次"},
    {"id": "partner", "name": "合作伙伴", "metric": "book_trades", "target": 1, "description": "挂单成交1笔"},
    {"id": "angler", "name": "水乡渔人", "metric": "fished", "target": 10, "description": "钓鱼10次"},
    {"id": "artisan", "name": "巧手匠人", "metric": "furniture", "target": 3, "description": "制作3件家具"},
    {"id": "good_neighbor", "name": "好邻居", "metric": "close_friends", "target": 3, "description": "与3位居民关系达到80"},
    {"id": "voter", "name": "议事新声", "metric": "votes", "target": 3, "description": "参与3次议事投票"},
    {"id": "lantern", "name": "灯火阑珊", "metric": "festivals", "target": 1, "description": "参加一次灯会"},
    {"id": "shopkeeper", "name": "开张大吉", "metric": "book_trades", "target": 3, "description": "挂单成交3笔"},
]

PERSONALITIES: dict[str, dict] = {
    "balanced": {"name": "随和", "wake": 0, "bed": 0},
    "introvert": {"name": "内向", "wake": 0, "bed": -2},
    "diligent": {"name": "勤劳", "wake": -1, "bed": 0},
    "merchant": {"name": "精明", "wake": 0, "bed": 0},
    "generous": {"name": "慷慨", "wake": 0, "bed": 0},
    "sociable": {"name": "爱热闹", "wake": 1, "bed": 1},
    "quiet": {"name": "安静", "wake": 0, "bed": -1},
}

PLAYERS: list[tuple[str, str]] = [
    ("zhangguo", "张果"),
    ("wangjue", "王崛"),
    ("lizhanbo", "李展博"),
    ("sunxiang", "孙祥"),
    ("qianjunhao", "钱俊昊"),
    ("yaofuen", "姚富恩"),
]
NPCS: list[dict] = [
    {"id": "npc-1", "name": "林溪", "personality": "introvert", "job": "gather", "bio": "果园里长大的姑娘，话不多，记性很好。"},
    {"id": "npc-2", "name": "陈禾", "personality": "diligent", "job": "chop", "bio": "天不亮就上山砍柴的木匠，和苏晴是夫妻。", "family": "a"},
    {"id": "npc-3", "name": "周木", "personality": "merchant", "job": "harvest_veg", "bio": "精打细算的菜农，熟悉每样东西的行情。"},
    {"id": "npc-4", "name": "许宁", "personality": "generous", "job": "harvest_flax", "bio": "织坊的常客，乐于分享，是陆川的姐姐。", "family": "b"},
    {"id": "npc-5", "name": "苏晴", "personality": "sociable", "job": "gather_honey", "bio": "养蜂人，镇上的消息她总是第一个知道。", "family": "a"},
    {"id": "npc-6", "name": "陆川", "personality": "quiet", "job": "forage", "bio": "喜欢在河边发呆的采药人。", "family": "b"},
]
NEWCOMERS: list[dict] = [
    {"name": "白芷", "personality": "diligent", "job": "forage", "bio": "从上游来的郎中，带着一箱草药。"},
    {"name": "顾远", "personality": "sociable", "job": "fish", "bio": "撑了半辈子船的船夫，想在雾河安家。"},
    {"name": "沈若", "personality": "merchant", "job": "weave", "bio": "走南闯北的布商，看中了蓝线织坊。"},
]
KIN = {"a": "夫妻", "b": "姐弟"}
