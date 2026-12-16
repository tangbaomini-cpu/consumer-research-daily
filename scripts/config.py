"""
消费行业投研日报 · 全局配置
可按需增删关注的基准指数、消费板块、A/港股消费龙头及关键词词典。
"""

# 1. 大盘基准指数（腾讯行情代码）
BENCHMARK_INDICES = [
    {"code": "sh000001", "name": "上证指数", "market": "A", "currency": ""},
    {"code": "sz399001", "name": "深证成指", "market": "A", "currency": ""},
    {"code": "sz399006", "name": "创业板指", "market": "A", "currency": ""},
    {"code": "hkHSI", "name": "恒生指数", "market": "HK", "currency": ""},
]

# 2. 核心消费板块（东方财富行业板块关键词匹配 + 重点关注的板块名）
CONSUMER_SECTOR_TARGETS = [
    "酿酒行业",
    "食品饮料",
    "美容护理",
    "商业百货",
    "旅游酒店",
    "纺织服装",
    "家电行业",
    "消费电子",
    "包装材料",
    "农牧饲渔",
]

# 3. 代表性消费龙头标的池（A 股 + 港股）
CONSUMER_LEADERS = [
    # A 股核心消费龙头
    {"code": "sh600519", "name": "贵州茅台", "market": "A", "sector": "白酒", "currency": "¥"},
    {"code": "sz000858", "name": "五粮液", "market": "A", "sector": "白酒", "currency": "¥"},
    {"code": "sh600809", "name": "山西汾酒", "market": "A", "sector": "白酒", "currency": "¥"},
    {"code": "sh605499", "name": "东鹏饮料", "market": "A", "sector": "软饮料", "currency": "¥"},
    {"code": "sh603288", "name": "海天味业", "market": "A", "sector": "调味品", "currency": "¥"},
    {"code": "sh600887", "name": "伊利股份", "market": "A", "sector": "乳制品", "currency": "¥"},
    {"code": "sh603605", "name": "珀莱雅", "market": "A", "sector": "美妆个护", "currency": "¥"},
    {"code": "sz000333", "name": "美的集团", "market": "A", "sector": "家电", "currency": "¥"},
    {"code": "sh601888", "name": "中国中免", "market": "A", "sector": "免税零售", "currency": "¥"},
    # 港股核心消费龙头
    {"code": "hk09992", "name": "泡泡玛特", "market": "HK", "sector": "潮玩IP", "currency": "HK$"},
    {"code": "hk09633", "name": "农夫山泉", "market": "HK", "sector": "软饮料", "currency": "HK$"},
    {"code": "hk02020", "name": "安踏体育", "market": "HK", "sector": "运动服饰", "currency": "HK$"},
    {"code": "hk06862", "name": "海底捞", "market": "HK", "sector": "餐饮连锁", "currency": "HK$"},
    {"code": "hk00291", "name": "华润啤酒", "market": "HK", "sector": "啤酒", "currency": "HK$"},
    {"code": "hk09896", "name": "名创优品", "market": "HK", "sector": "新零售", "currency": "HK$"},
    {"code": "hk03690", "name": "美团-W", "market": "HK", "sector": "本地生活", "currency": "HK$"},
]

# 4. 消费细分赛道关键词分类字典
SECTOR_KEYWORDS = {
    "食品饮料": ["白酒", "啤酒", "饮料", "乳业", "零食", "调味品", "茅台", "农夫山泉", "东鹏", "伊利", "蒙牛", "食品", "烘焙", "预制菜"],
    "餐饮茶饮": ["餐饮", "茶饮", "咖啡", "奶茶", "火锅", "海底捞", "瑞幸", "蜜雪", "霸王茶姬", "喜茶", "库迪", "快餐", "门店"],
    "美妆个护": ["美妆", "护肤", "化妆品", "医美", "珀莱雅", "彩妆", "个护", "香水", "抗衰", "功效护肤", "口腔"],
    "消费电子 / 智能硬件": ["消费电子", "AR眼镜", "AI眼镜", "智能穿戴", "耳机", "扫地机器人", "家电", "智能硬件", "雷鸟", "影石", "大疆"],
    "服饰鞋履 / 户外运动": ["服饰", "鞋履", "户外", "运动", "安踏", "李宁", "始祖鸟", "露营", "潮牌", "羽绒服", "德训鞋", "男装", "女装"],
    "潮玩IP / 宠物新消费": ["潮玩", "盲盒", "泡泡玛特", "谷子经济", "宠物", "猫粮", "狗粮", "潮玩IP", "文创", "二次元"],
    "商贸零售 / 电商渠道": ["零售", "商超", "胖东来", "山姆", "名创优品", "电商", "直播带货", "即时零售", "美团", "京东", "拼多多", "免税", "会员店"],
    "酒旅出行 / 消费服务": ["文旅", "酒店", "旅游", "免税", "航空", "演唱会", "票务", "演出"],
}

# 5. 一级市场投融资识别关键词
DEAL_KEYWORDS = [
    "融资", "领投", "跟投", "天使轮", "种子轮", "Pre-A", "A轮", "A+轮", "B轮", "B+轮",
    "C轮", "D轮", "战略投资", "战略融资", "数千万", "数亿元", "亿元", "股权融资", "并购", "收购",
]

IPO_KEYWORDS = [
    "IPO", "上市", "招股书", "递表", "港交所", "挂牌", "聆讯", "敲钟", "二次上市", "主板",
]

# 6. Google News RSS 查询模板（会根据周一/平日自动拼接 when:3d 或 when:1d）
GOOGLE_NEWS_DEAL_QUERIES = [
    "消费 融资 (天使轮 OR A轮 OR B轮 OR C轮 OR 战略投资 OR 数千万 OR 数亿元)",
    "(食品饮料 OR 餐饮 OR 美妆 OR 消费电子 OR 户外 OR 宠物 OR 潮玩 OR 零售) 融资",
    "(消费 OR 餐饮 OR 食品 OR 零售 OR 茶饮) (IPO OR 港交所 OR 递表 OR 挂牌 OR 并购)",
]

GOOGLE_NEWS_INDUSTRY_QUERIES = [
    "(新消费 OR 消费行业 OR 食品饮料 OR 茶饮 OR 零售) (业绩 OR 增长 OR 门店 OR 出海 OR 财报)",
    "(茅台 OR 农夫山泉 OR 泡泡玛特 OR 胖东来 OR 蜜雪冰城 OR 霸王茶姬 OR 瑞幸 OR 东鹏饮料 OR 名创优品)",
    "(社零 OR 消费数据 OR 促消费 OR 消费升级 OR 潮玩 OR 宠物经济 OR AI眼镜)",
]
