import type { Ad, Fact, Fit, Kind, Light, ProviderName, Purpose } from "../types/api";

export const PURPOSE_LABEL: Record<Purpose, string> = {
  interview: "面试",
  exam: "考试",
  hackathon: "参赛",
  conference: "参会",
};

export const STAGE3_LABEL: Record<Purpose, string> = {
  interview: "面试当天",
  exam: "考试当天",
  hackathon: "比赛当天",
  conference: "会议当天",
};

export const KIND_LABEL: Record<Kind, string> = {
  housing_policy: "住宿与驿站政策",
  subsidy_policy: "补贴政策",
  shuttle_transit: "园区接驳专线",
  commute_estimate: "交通通勤估算",
  ad_lead: "站外引流风险",
  subjective_tip: "个人主观体验",
  venue_env: "园区现场环境",
};

export const FACT_LABEL: Record<Fact, string> = {
  verified: "有官方依据",
  needs_check: "待确认",
  conflict: "与官方依据冲突",
  expired: "政策已停止",
  insufficient_info: "信息不足",
};

export const FIT_LABEL: Record<Fit, string> = {
  applicable: "初筛适用",
  not_applicable: "当前不适用",
  conditional: "需补充条件",
  unknown: "无法判断适用性",
};

export const AD_LABEL: Record<Ad, string> = {
  none: "无引流风险",
  suspected_ad: "疑似营销推广",
  off_platform_lead: "站外引流风险",
};

export const LIGHT_LABEL: Record<Light, string> = {
  green: "可用参考",
  yellow: "待确认",
  red: "风险 / 不适用",
};

export const REASON_TEXT: Record<string, string> = {
  SINGLE_LIMIT_EXCEEDED: "超出宁青驿站单次入住天数上限（一类5天 / 二类10天）",
  ANNUAL_LIMIT_EXCEEDED: "超出宁青驿站全年累计天数上限（一类15天 / 二类30天）",
  APPLICATION_LIMIT_REACHED: "当年累计申请次数已达 3 次上限（跨站点共用）",
  QUOTA_EXHAUSTED: "年度跨站折算额度已达 30 单位上限（一类1天=二类2天）",
  UNCONDITIONAL_CLAIM: "无条件免费住承诺与官方资格审核及单次上限冲突",
  ELIGIBILITY_REQUIRED: "须符合来宁求职/入职及无自有住房等官方审核条件",
  CHECK_HOTEL_REIMBURSEMENT: "南京无市级普惠商业酒店补贴，需向邀请企业 HR 或主办方核实报销口径",
  VERIFY_PRICE: "缺少房源明细、租期与费用构成，需现场核实并防陌生人收定金",
  NOT_DAILY: "接驳专线仅在工作日早晚高峰试运营，并非每天全天运行",
  PERSONAL_EXPERIENCE: "属于个人主观现场感受，请以官方通知或现场指引为准",
  MISSING_CHECK_IN: "未填写预计入住日期，暂无法核验年度额度",
  MISSING_STAY_DAYS: "未填写入住天数，暂无法计算跨站折算",
  MISSING_TIER: "未选择驿站类别（一类/二类），暂无法计算单次与折算上限",
  POLICY_STOPPED: "原南京市1000元一次性面试补贴已自 2025-01-01 起停止",
  HISTORICAL_ONLY: "该补贴仅在历史上存在，当前不可申领",
  POLICY_UNIDENTIFIED: "非官方结构化库内已收录市级政策，请以企业/主办方口径为准",
  NON_WORKDAY: "计划乘车日期为非工作日（周末或法定节假日），不在公告覆盖范围",
  OFF_PEAK: "计划乘车时间不在工作日早晚高峰（07:30–09:30 / 17:30–19:30）",
  CHECK_CALENDAR: "调休周末或日历未覆盖日期，请以现场班次为准",
  MISSING_BOARDING: "未填写计划到站乘车时间，暂无法确认赶得上接驳车",
  IN_WINDOW: "计划乘车时间落在已公布工作日高峰试运营时段内",
  DAILY_CLAIM_CONFLICT: "公告仅覆盖工作日早晚高峰，并非每天全天运行",
  MISSING_ORIGIN: "原帖缺少明确出发起点，严禁凭空估算通勤分钟数",
  MISSING_DESTINATION: "原帖缺少明确目的地",
  MISSING_MODE: "原帖缺少明确出行方式",
  AMBIGUOUS_PLACE: "地点名称存在多个候选位置，请进一步明确",
  ROUTE_UNAVAILABLE: "外部路径估算暂不可用，请以官方地图核对",
  SUBJECTIVE_EXPERIENCE: "属于个人主观经历，不可直接推广为通用标准",
  OFF_PLATFORM_LEAD: "包含诱导添加微信、扫码进群或私下联系等站外引流风险",
  SUSPECTED_AD: "包含明显推广或承诺性营销话术，请谨慎甄别",
  PRICE_UNVERIFIED: "缺少具体房源、房型与租赁条件，价格无法核验",
  NOT_JOB_PURPOSE: "当前为纯参赛/参会行程，不符合求职入职类驿站公开申请条件",
  HOUSING_INELIGIBLE: "本人及家庭在宁已有住房或未满足毕业离校条件",
  CONDITIONAL_ELIGIBILITY: "部分个人资格条件未填写或处于临界口径（含博士生专项通道），请前往官方入口确认",
};

export function formatReason(code: string): string {
  return REASON_TEXT[code] ?? code;
}

export const PROVIDER_LABEL: Record<ProviderName, string> = {
  ok: "正常",
  degraded: "已降级（本地规则）",
  unavailable: "暂不可用",
  disabled: "未启用",
  not_requested: "未调用",
  refresh_required: "等待刷新",
};

export const LIGHT_PRIORITY: Record<Light, number> = {
  red: 3,
  yellow: 2,
  green: 1,
};

/**
 * 默认演示样本（与 backend/data/demo_posts.json 严格一致）
 */
export const DEMO_POST_TEXT =
  "【演示样本】月租1200，加我微信直接安排。宁青驿站随便免费住30天。现在还能领1000元面试补贴。地铁10分钟直达云密城。天隆寺出来天天有免费接驳车。穿拖鞋面试也能过。";

export function createDefaultContext(): {
  purpose: Purpose;
  arrivalDate: string;
  arrivalTime: string;
  eventDate: string;
  eventTime: string;
  boardingTime: string;
  arrivalHub: string;
  needsLodging: boolean;
  checkIn: string;
  days: number | null;
  tier: "A" | "B" | null;
} {
  return {
    purpose: "interview",
    arrivalDate: "2026-12-19",
    arrivalTime: "17:00",
    eventDate: "2026-12-21",
    eventTime: "10:00",
    boardingTime: "08:00",
    arrivalHub: "南京南站",
    needsLodging: true,
    checkIn: "2026-12-20",
    days: 2,
    tier: "B",
  };
}
