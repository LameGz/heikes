"""识别明确的目的地，区分出发地、时区和企业名称中的城市。"""

import re

CITIES = frozenset("""
南京 上海 北京 杭州 深圳 广州 苏州 成都 武汉 西安 合肥 重庆 天津 青岛 长沙 厦门
无锡 常州 南通 扬州 镇江 徐州 泰州 盐城 宿迁 淮安 连云港 宁波 温州 嘉兴 绍兴 金华 湖州
福州 泉州 济南 烟台 郑州 洛阳 南昌 昆明 贵阳 兰州 太原 石家庄 大连 沈阳 长春 哈尔滨
佛山 珠海 东莞 惠州 中山 南宁 海口 三亚 西宁 银川 拉萨 乌鲁木齐 呼和浩特 香港 澳门 台北
芜湖 大理 桂林 保定 唐山 威海 淄博 绵阳 义乌 昆山 常熟 嘉善 张家港
""".split())
CITY = re.compile(r"(" + "|".join(sorted(CITIES, key=len, reverse=True)) + r")市?")


def explicit_city(text: str, hint: str | None = None) -> str | None:
    directed = fallback = None
    candidates = set()
    for match in CITY.finditer(text):
        before, after = text[:match.start()].rstrip(), text[match.end():].lstrip()
        if after.startswith(("时间", "时区", "出发", "坐车去", "飞往", "前往")):
            continue
        if before.endswith(("从", "来自", "不去", "不是", "离开")):
            continue
        if before.endswith(("去", "到", "往", "赴", "在", "来", "抵达", "改为", "城市是", "目的地是")):
            directed = match[1]
        elif not re.match(r"(?:研发中心|研究所|分公司|分部|时间)", after):
            fallback = match[1]
        else:
            continue
        candidates.add(match[1])
    # 模型只能在原话里出现且没有被排除的候选地之间消歧。
    suggested = (hint or "").removesuffix("市")
    return directed or (suggested if suggested in candidates else fallback)


def coverage_notice(city: str) -> str:
    return f"当前深度覆盖南京软件谷，暂未接入{city}本地接驳与政策。"
