"""Stage 0 话语归属切分器：在所有槽位抽取与偏好学习之前物理隔离引用、本人事实、假设与控制指令。"""

import re

from app.privacy.redaction import FULLWIDTH, mask_pii
from app.schemas.router import CoreferenceBinding, PartitionResult, UtteranceSegment

CLAUSE_RE = re.compile(r"[^，,。；;！!？?\r\n]+")

_CTRL_ADV = r"(?:再|继续|帮我|给我|替我|自动|偷偷|擅自)*"
CONTROL_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("no_save", re.compile(
        rf"(?:请|先)?(?:别|不要|不用|勿|无需|不){_CTRL_ADV}(?:记入|写入|保存|存成|存下|创建|生成)(?:我的|这条|本次|任何|该)?(?:行程|计划|记录|草稿|经验|信息)?"
        rf"|(?:请|先)?(?:别|不要|不用|勿|无需){_CTRL_ADV}记录(?!.*偏好)"
    )),
    ("no_memory_learn", re.compile(
        rf"(?:请|先)?(?:别|不要|不用|勿|无需){_CTRL_ADV}(?:记住|学习|记录|存下)(?:这些|这个|偏好|我的偏好)?"
    )),
    ("no_external_search", re.compile(r"(?:别|不要|不用|无需)(?:再|重新)?(?:搜|搜索|查|拉取|抓取)(?:帖子|全网|小红书|牛客|社区)")),
    ("no_publish", re.compile(r"(?:别|不要|不用|先不)(?:再)?(?:公开|发布|发帖|群发|发到群里)")),
)

OTHER_PERSON_RE = re.compile(
    r"帮(?:我)?(?:朋友|同学|同事|室友|家人)|替(?:朋友|同学|别人)|我(?:朋友|同学|同事|室友)|只帮[他她]查|[他她](?:下周|明天|后天|周[一二三四五六日天]|去|住|能不?能)"
)
HYPOTHETICAL_RE = re.compile(
    r"(?:假如|假设|要是|如果)(?:我)?|哪个(?:更好|划算|合适|方便)|模拟(?:一下|对比)?|(?<!面)试算(?!法)(?:一下)?"
)
_ATTR_SOURCES = (
    r"(?:小红书|牛[客哥]|知乎|微博|抖音|网上?|网帖|网传|帖子|攻略|有人|别人|朋友|同事|同学|室友|学长|学姐|师兄|师姐|老师|导师|面试官|前辈|作者|博主|楼主|网友|坊间)"
)
ATTRIBUTION_PREFIX_RE = re.compile(
    rf"(?:{_ATTR_SOURCES}(?:上|里|中)?(?:说|写着?|提到|称|讲|表示|传闻?))"
    r"|(?:听说|据说|传言|传闻|网传|坊间传闻|有人传|看到(?:一篇|一个|有)?(?:帖子|攻略)(?:说|写着?|提到|称)?)"
)
# 仅明确的第一人称主体（“我”或独立“本人”，排除“我朋友/作者本人/同事本人”与裸“自己”）才退出第三方引述作用域！
FIRST_PERSON_SWITCH_RE = re.compile(
    r"(?<![他她它])(?:我(?:自己)?(?!的?(?:朋友|同学|同事|室友|家人))|(?<![者主友事学长姐弟妹兄师官辈人方])本人)"
)
# 独立第三方主语陈述（如“作者自己喜欢地铁”“作者本人喜欢地铁”“同事喜欢地铁”），不含第一人称“我”时归第三方引用，严禁学习为本人偏好
THIRD_PARTY_SUBJECT_RE = re.compile(
    r"^(?:(?:那|这)?(?:个|位|名)?)?(?:作者|博主|楼主|网友|原[pP][oO]|同事|同学|朋友|室友|学长|学姐|学弟|学妹|师兄|师姐|老师|导师|面试官|前辈|别人|人家|对方|他|她)"
    r"(?:自己|本人|们)?"
)
VERIFY_QUESTION_ONLY_RE = re.compile(
    r"^(?:这|这个|这条|那|这个说法)?(?:是)?(?:真的吗|真的假的|靠谱吗|可靠吗|能信吗|对吗|对不对|准吗|准确吗|还能用吗|还能领吗|行吗|可行吗|是不是真的)$"
)
VERIFY_SUFFIX_RE = re.compile(
    r"(?:是真的吗|真的吗|真的假的|靠谱吗|可靠吗|能信吗|对不对|是不是真的)\s*$"
)
CLAIM_ASSERTION_RE = re.compile(
    r"(?:宁青|驿站|补贴|接驳|班车|专线|地铁|直达|免费住|连住|随便住|1000元|每\d+分钟|一类|二类|单次|全年)"
)
SELF_ACTION_RE = re.compile(
    r"(?:^|[，,。])(?:那|顺便|另外|而且|但是|不过|其实)?(?:我|本人|自己)(?:这周|下周|明天|后天|今天|周[一二三四五六日天]|那天|当天|这天|\d|\s)*(?:要|想|打算|准备|计划|去|到|来|赴|住|改|考|面|参|只住|不住|不打算)"
)
GOAL_RE = re.compile(
    r"(?:怎么办|怎么走|怎么去|怎么安排|怎么选|帮我|请问|想问|查一下|查查|核验|鉴别|看看|告诉我|还有吗|能用吗|需要.+吗|有(?:没有)?(?:去过|预约|接驳|补贴|推荐)|改成|换到|改期|能进吗)"
)
COREF_DAY_RE = re.compile(r"(那天|当天|这天|同一天)")
DATE_TOKEN_RE = re.compile(
    r"(?:下个?|本|这)?(?:周|星期|礼拜)[一二三四五六日天]|今天|明天|后天|\d{1,2}月\d{1,2}[日号]?|周末"
)
NEGATED_DATE_RE = re.compile(
    r"不是\s*((?:下个?|本|这)?(?:周|星期|礼拜)[一二三四五六日天]|今天|明天|后天|\d{1,2}月\d{1,2}[日号]?|周末)(?:去|到|面试|考试|参赛|参会)?"
    r"|((?:下个?|本|这)?(?:周|星期|礼拜)[一二三四五六日天]|今天|明天|后天|\d{1,2}月\d{1,2}[日号]?|周末)\s*(?:不去|不到|取消|改期|不来了|不走了)"
)
NEGATED_NIGHTS_RE = re.compile(r"(?:不住|不要住|不用住|不是住)\s*(?:\d+|[一二两三四五六七八九十]+)\s*[晚夜天]")
# 结构性引号隔离：
# 1) 带明确第三方来源 + 明确引述动词/标点的引号块（长度 ≥ 2）整体锁定为第三方引用，绝不允许吞掉“不要再保存/别保存”等控制词；
# 2) 独立长引号块（长度 ≥ 6）本身锁定为第三方引用，绝不吞掉引号前文本！
_QUOTE_BODY = r"(?:「[^」]{2,}」|『[^』]{2,}』|“[^”]{2,}”|\"[^\"]{2,}\"|‘[^’]{2,}’|'[^']{2,}')"
_LONG_QUOTE_BODY = r"(?:「[^」]{6,}」|『[^』]{6,}』|“[^”]{6,}”|\"[^\"]{6,}\"|‘[^’]{6,}’|'[^']{6,}')"
QUOTED_ATTR_BLOCK_RE = re.compile(
    rf"(?:(?:{_ATTR_SOURCES}|听说|据说|传言|传闻)"
    rf"(?:上|里|中)?(?:说|写着?|提到|称|讲|表示|传闻?|声称|原话|原文)?[:：]?\s*{_QUOTE_BODY})"
    rf"|{_LONG_QUOTE_BODY}"
)
ANY_QUOTE_SPAN_RE = re.compile(_QUOTE_BODY)
SENTENCE_END_RE = re.compile(r"[。；;！!？?\r\n]")


def _strip_attribution_lead(clause: str) -> str:
    cleaned = re.sub(r"^[^「『“\"‘']{0,16}[:：]\s*(?=[「『“\"‘'])", "", clause.strip())
    cleaned = re.sub(
        r"^(?:我在)?(?:小红书|牛[客哥]|知乎|微博|抖音|网上?|网帖|网传|帖子|攻略|有人|别人|朋友|坊间)(?:上|里|中)?(?:说|写着?|提到|称|讲|表示|传闻?)?[:：,\s]*",
        "",
        cleaned,
    )
    cleaned = re.sub(r"^(?:听说|据说|传言|传闻|网传|坊间传闻|看到(?:一篇|一个|有)?(?:帖子|攻略)(?:说|写着?|提到|称)?)[:：,\s]*", "", cleaned)
    cleaned = VERIFY_SUFFIX_RE.sub("", cleaned).strip(" “”\"‘'’「」『』？?。")
    return cleaned or clause.strip()


def _sanitize_negated_user_fact(text: str) -> str:
    """移除用户显式否定的日期与晚数（如“我周三不去，改周五”“我不住两晚，只住一晚”），避免下游错抽。"""
    cleaned = NEGATED_DATE_RE.sub("", text)
    cleaned = NEGATED_NIGHTS_RE.sub("", cleaned)
    return cleaned.strip(" ，,")


def _extract_clauses_preserving_quotes(masked: str) -> list[tuple[int, int, str, bool]]:
    """先整体锁定带引述前缀的引号块（防止内部逗号把他人原帖拆成 user_fact），其余按标点切句。"""
    spans = [m.span() for m in QUOTED_ATTR_BLOCK_RE.finditer(masked)]
    result: list[tuple[int, int, str, bool]] = []
    cursor = 0
    for q_start, q_end in spans:
        if cursor < q_start:
            for cm in CLAUSE_RE.finditer(masked, cursor, q_start):
                if cm[0].strip():
                    result.append((cm.start(), cm.end(), cm[0].strip(), False))
        result.append((q_start, q_end, masked[q_start:q_end].strip(), True))
        cursor = q_end
    if cursor < len(masked):
        for cm in CLAUSE_RE.finditer(masked, cursor, len(masked)):
            if cm[0].strip():
                result.append((cm.start(), cm.end(), cm[0].strip(), False))
    return result


def partition_utterance(user_message: str, quoted_post_text: str | None = None) -> PartitionResult:
    """把用户输入切分为五类带归属语义的片段，绝不让引用内容或假设渗入本人槽位。"""
    masked = mask_pii(user_message).translate(FULLWIDTH).strip()
    raw_clauses = _extract_clauses_preserving_quotes(masked)

    segments: list[UtteranceSegment] = []
    control_flags: set[str] = set()
    # 优先对所有引号外文本扫描控制指令，确保任何前缀/标点组合都绝不可能吞掉引号外的禁存/禁学指令
    unquoted_text = ANY_QUOTE_SPAN_RE.sub(" ", masked)
    for flag, pat in CONTROL_PATTERNS:
        if pat.search(unquoted_text):
            control_flags.add(flag)
            if flag == "no_save":
                control_flags.add("no_memory_learn")
    for_other_person = False
    is_hypothetical = False
    in_attribution = False
    prev_end = 0

    # 第一遍：逐子句分类（维护同句内非引号间接引述作用域 in_attribution，遇句末标点或第一人称立刻退出）
    for idx, (start, end, clause, is_quoted_block) in enumerate(raw_clauses):
        if idx > 0 and SENTENCE_END_RE.search(masked[prev_end:start]):
            in_attribution = False
        prev_end = end

        # 0. 带引述前缀或长段引号内容，无条件归为第三方引用，内部逗号与第一人称绝不穿透！
        if is_quoted_block:
            in_attribution = False
            segments.append(UtteranceSegment(kind="attributed_claim", start=start, end=end, text=clause, subject_owner="third_party"))
            continue

        # 1. 控制指令优先级最高
        matched_control = False
        for flag, pat in CONTROL_PATTERNS:
            if pat.search(clause):
                control_flags.add(flag)
                if flag == "no_save":
                    control_flags.add("no_memory_learn")
                matched_control = True
        if matched_control:
            in_attribution = False
            # 如果子句里只有控制指令，直接标为 control；若前半句混了任务，按控制片段记录后继续提取其余语义
            stripped_ctrl = clause
            for _, pat in CONTROL_PATTERNS:
                stripped_ctrl = pat.sub("", stripped_ctrl)
            if len(stripped_ctrl.strip(" ，,。、；;先请顺便")) < 3:
                segments.append(UtteranceSegment(kind="control", start=start, end=end, text=clause, subject_owner="system"))
                continue

        # 2. 代他人查询 / 假设模拟
        if OTHER_PERSON_RE.search(clause):
            in_attribution = False
            for_other_person = True
            control_flags.update({"no_save", "no_memory_learn"})
            segments.append(UtteranceSegment(kind="hypothetical", start=start, end=end, text=clause, subject_owner="other_person"))
            continue
        if HYPOTHETICAL_RE.search(clause) and not ATTRIBUTION_PREFIX_RE.search(clause):
            in_attribution = False
            is_hypothetical = True
            control_flags.update({"no_save", "no_memory_learn"})
            segments.append(UtteranceSegment(kind="hypothetical", start=start, end=end, text=clause, subject_owner="self"))
            continue

        # 3. 明确的第三方引用 / 网帖说法 / 独立第三方主语陈述（如“作者自己喜欢地铁”“同事喜欢地铁”）
        if ATTRIBUTION_PREFIX_RE.search(clause) or (
            THIRD_PARTY_SUBJECT_RE.search(clause) and not re.search(r"我", clause)
        ):
            in_attribution = True
            segments.append(UtteranceSegment(kind="attributed_claim", start=start, end=end, text=clause, subject_owner="third_party"))
            continue

        # 4. 紧跟在断言后面的纯真假追问（“是真的吗？”“靠谱吗？”）
        if VERIFY_QUESTION_ONLY_RE.match(clause):
            in_attribution = False
            ref = len(segments) - 1 if segments else None
            # 如果前一句本来被误判成 user_fact 但实际是第三方政策/接驳/住宿断言且不含“我”，反标为 attributed_claim
            if ref is not None and segments[ref].kind == "user_fact":
                prev = segments[ref]
                if CLAIM_ASSERTION_RE.search(prev.text) and not SELF_ACTION_RE.search(prev.text):
                    segments[ref] = prev.model_copy(update={"kind": "attributed_claim", "subject_owner": "third_party"})
            segments.append(UtteranceSegment(kind="user_goal", start=start, end=end, text=clause, subject_owner="self", refers_to_segment=ref))
            continue

        # 4.5 处于同句间接引述作用域内：仅遇到明确第一人称（“我/本人”，不含“作者自己”）或显式诉求才退出，否则归为第三方引用
        if in_attribution:
            if FIRST_PERSON_SWITCH_RE.search(clause) or GOAL_RE.search(clause):
                in_attribution = False
            else:
                segments.append(UtteranceSegment(kind="attributed_claim", start=start, end=end, text=clause, subject_owner="third_party"))
                continue

        # 5. 单句自带真假追问（如“宁青驿站可以随便连住60天是真的吗”或“天隆寺接驳晚上11点有车吗”）
        if VERIFY_SUFFIX_RE.search(clause) and CLAIM_ASSERTION_RE.search(clause) and not SELF_ACTION_RE.search(clause):
            segments.append(UtteranceSegment(kind="attributed_claim", start=start, end=end, text=clause, subject_owner="third_party"))
            continue

        # 5.5 问号结尾的子句（如“我喜欢地铁？”）：保留尾部问号并区分纯疑问与行程事实，避免下游把疑问句当成肯定偏好
        is_question_clause = end < len(masked) and masked[end] in ("?", "？")
        clause_out = f"{clause}?" if is_question_clause else clause

        # 6. 本人事实 vs 本人诉求
        has_self_fact = bool(
            SELF_ACTION_RE.search(clause)
            or re.search(r"(?:今天|明天|后天|下?周[一二三四五六日天]|星期[一二三四五六日天]|\d{1,2}月\d{1,2}|从.+出发|南京南站|禄口|云密城|住[一二两三\d]+[晚夜天]|不住|不过夜|自订|华为|中兴|润和|满帮|诚迈|浩鲸|亚信|算法|后端|前端|测试|产品|江宁|赣州|苏州|上海|杭州|北京|深圳)", clause)
        )
        has_goal = bool(GOAL_RE.search(clause)) or is_question_clause

        if has_self_fact and not (for_other_person and not re.search(r"我(?:去|到|住|要|想|面试|考|参)", clause)):
            segments.append(UtteranceSegment(kind="user_fact", start=start, end=end, text=clause_out, subject_owner="self"))
        elif has_goal:
            segments.append(UtteranceSegment(kind="user_goal", start=start, end=end, text=clause_out, subject_owner="self"))
        else:
            # 兜底：若已处于代他人模式且未切换回本人，归 hypothetical；否则如果包含可核验政策/接驳说法且后面紧跟真假问句会在下一轮改标
            if for_other_person:
                segments.append(UtteranceSegment(kind="hypothetical", start=start, end=end, text=clause_out, subject_owner="other_person"))
            else:
                segments.append(UtteranceSegment(kind="user_fact", start=start, end=end, text=clause_out, subject_owner="self"))

    # 第二遍：检测显式指代（如“听说周六没接驳，那天我也要去怎么办？”）
    coreferences: list[CoreferenceBinding] = []
    last_claim_date: tuple[int, str] | None = None
    for idx, seg in enumerate(segments):
        if seg.kind == "attributed_claim":
            if dm := DATE_TOKEN_RE.search(seg.text):
                last_claim_date = (idx, dm[0])
        elif seg.kind in ("user_fact", "user_goal") and last_claim_date is not None:
            if cm := COREF_DAY_RE.search(seg.text):
                # 仅当本句有本人动作（如“那天我也要去”）才建立指代绑定，不替未表达本人出行的人脑补日期
                if re.search(r"我|本人|自己", seg.text):
                    claim_idx, claim_day = last_claim_date
                    coreferences.append(CoreferenceBinding(
                        field="event_date",
                        surface=cm[1],
                        resolved_value=claim_day,
                        from_segment=claim_idx,
                        resolution="explicit_coreference",
                        status="inferred",
                    ))
                    segments[idx] = seg.model_copy(update={"refers_to_segment": claim_idx})

    # 如果整个输入里包含“只帮他/她查”，禁止任何前段被当成本人事实
    if for_other_person:
        for idx, seg in enumerate(segments):
            if seg.kind == "user_fact" and not re.search(r"我自己|我本人|我也要", seg.text):
                segments[idx] = seg.model_copy(update={"kind": "hypothetical", "subject_owner": "other_person"})

    # 聚合三路纯净文本
    claim_parts = [_strip_attribution_lead(s.text) for s in segments if s.kind == "attributed_claim"]
    if quoted_post_text and quoted_post_text.strip():
        claim_parts.append(mask_pii(quoted_post_text.strip()))
    user_fact_parts = [_sanitize_negated_user_fact(s.text) for s in segments if s.kind == "user_fact"]
    user_goal_parts = [s.text for s in segments if s.kind == "user_goal"]
    hypothetical_parts = [s.text for s in segments if s.kind == "hypothetical"]

    # 如果本句只说“我不是周六去，是周三”，确保合并后的 user_fact_text 保留修正后的内容
    user_fact_text = "，".join(p for p in user_fact_parts if p)
    # 若有显式指代，把受标记的日期补充在推断注释而不是盲目污染原句；下游按 coreferences 读取
    return PartitionResult(
        raw_masked=masked,
        segments=segments,
        attributed_claim_text="\n".join(p for p in claim_parts if p),
        user_fact_text=user_fact_text,
        user_goal_text="，".join(user_goal_parts),
        hypothetical_text="，".join(hypothetical_parts),
        control_flags=sorted(control_flags),
        for_other_person=for_other_person,
        is_hypothetical=is_hypothetical,
        coreferences=coreferences,
    )
