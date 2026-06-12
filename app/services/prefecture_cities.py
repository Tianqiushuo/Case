"""全国地级行政区（市/州/盟）→ 省级关键词，用于 city_matches_province 校验。"""
from __future__ import annotations

import re

_CITY_SUFFIX_RE = re.compile(r"([\u4e00-\u9fff]{2,8}[市州盟])$")
_CITY_ORG_PREFIXES = ("中共", "中国共产主义青年团", "国家税务总局", "中国")
_REQ_CITY_PREFIX_RE = re.compile(
    r"^.*?(?:要求|需要|须|应)(?:建设|实现|完成|搭建)?(?:覆盖|建设)?"
)


def admin_city_prefix(city: str) -> str:
    c = (city or "").strip()
    for suffix in ("市", "州", "盟"):
        if c.endswith(suffix):
            return c[: -len(suffix)]
    return c


def _strip_province_tokens(city: str, province: str | None) -> str:
    c = city.strip()
    if not province:
        return c
    tokens: list[str] = []
    p = province.strip()
    tokens.append(p)
    for suffix in ("壮族自治区", "维吾尔自治区", "回族自治区", "自治区", "省", "市"):
        short = p.replace(suffix, "")
        if short and short not in tokens:
            tokens.append(short)
    for token in sorted(tokens, key=len, reverse=True):
        if len(token) >= 2 and c.startswith(token):
            return c[len(token) :].strip()
    return c


def canonical_city_display(city: str | None, province: str | None = None) -> str:
    """统一展示用地市名：安徽省安庆市/中共安庆市 → 安庆市。"""
    if not city or not str(city).strip():
        return ""
    c = str(city).strip()
    if _REQ_CITY_PREFIX_RE.match(c) or "建设覆盖" in c:
        stripped = _REQ_CITY_PREFIX_RE.sub("", c, count=1).strip()
        if stripped:
            c = stripped
    for _ in range(4):
        prev = c
        c = _strip_province_tokens(c, province)
        for prefix in _CITY_ORG_PREFIXES:
            if c.startswith(prefix):
                c = c[len(prefix) :].strip()
                break
        if c == prev:
            break
    m = _CITY_SUFFIX_RE.search(c)
    if m:
        return m.group(1)
    m = re.match(r"^([\u4e00-\u9fff]{2,8}市)", c)
    if m:
        return m.group(1)
    return c


PROVINCE_PREFECTURES: dict[str, tuple[str, ...]] = {
    "北京": ("北京",),
    "上海": ("上海",),
    "天津": ("天津",),
    "重庆": ("重庆",),
    "河北": (
        "石家庄", "唐山", "秦皇岛", "邯郸", "邢台", "保定", "张家口", "承德",
        "沧州", "廊坊", "衡水",
    ),
    "山西": (
        "太原", "大同", "阳泉", "长治", "晋城", "朔州", "晋中", "运城", "忻州",
        "临汾", "吕梁",
    ),
    "内蒙古": (
        "呼和浩特", "包头", "乌海", "赤峰", "通辽", "鄂尔多斯", "呼伦贝尔",
        "巴彦淖尔", "乌兰察布", "兴安", "锡林郭勒", "阿拉善",
    ),
    "辽宁": (
        "沈阳", "大连", "鞍山", "抚顺", "本溪", "丹东", "锦州", "营口", "阜新",
        "辽阳", "盘锦", "铁岭", "朝阳", "葫芦岛",
    ),
    "吉林": (
        "长春", "吉林", "四平", "辽源", "通化", "白山", "松原", "白城", "延边",
    ),
    "黑龙江": (
        "哈尔滨", "齐齐哈尔", "鸡西", "鹤岗", "双鸭山", "大庆", "伊春", "佳木斯",
        "七台河", "牡丹江", "黑河", "绥化", "大兴安岭",
    ),
    "江苏": (
        "南京", "无锡", "徐州", "常州", "苏州", "南通", "连云港", "淮安", "盐城",
        "扬州", "镇江", "泰州", "宿迁",
    ),
    "浙江": (
        "杭州", "宁波", "温州", "嘉兴", "湖州", "绍兴", "金华", "衢州", "舟山",
        "台州", "丽水",
    ),
    "安徽": (
        "合肥", "芜湖", "蚌埠", "淮南", "马鞍山", "淮北", "铜陵", "安庆", "黄山",
        "滁州", "阜阳", "宿州", "六安", "亳州", "池州", "宣城",
    ),
    "福建": (
        "福州", "厦门", "莆田", "三明", "泉州", "漳州", "南平", "龙岩", "宁德",
    ),
    "江西": (
        "南昌", "景德镇", "萍乡", "九江", "新余", "鹰潭", "赣州", "吉安", "宜春",
        "抚州", "上饶",
    ),
    "山东": (
        "济南", "青岛", "淄博", "枣庄", "东营", "烟台", "潍坊", "济宁", "泰安",
        "威海", "日照", "临沂", "德州", "聊城", "滨州", "菏泽",
    ),
    "河南": (
        "郑州", "开封", "洛阳", "平顶山", "安阳", "鹤壁", "新乡", "焦作", "濮阳",
        "许昌", "漯河", "三门峡", "南阳", "商丘", "信阳", "周口", "驻马店", "济源",
    ),
    "湖北": (
        "武汉", "黄石", "十堰", "宜昌", "襄阳", "鄂州", "荆门", "孝感", "荆州",
        "黄冈", "咸宁", "随州", "恩施",
    ),
    "湖南": (
        "长沙", "株洲", "湘潭", "衡阳", "邵阳", "岳阳", "常德", "张家界", "益阳",
        "郴州", "永州", "怀化", "娄底", "湘西",
    ),
    "广东": (
        "广州", "韶关", "深圳", "珠海", "汕头", "佛山", "江门", "湛江", "茂名",
        "肇庆", "惠州", "梅州", "汕尾", "河源", "阳江", "清远", "东莞", "中山",
        "潮州", "揭阳", "云浮",
    ),
    "广西": (
        "南宁", "柳州", "桂林", "梧州", "北海", "防城港", "钦州", "贵港", "玉林",
        "百色", "贺州", "河池", "来宾", "崇左",
    ),
    "海南": ("海口", "三亚", "三沙", "儋州"),
    "四川": (
        "成都", "自贡", "攀枝花", "泸州", "德阳", "绵阳", "广元", "遂宁", "内江",
        "乐山", "南充", "眉山", "宜宾", "广安", "达州", "雅安", "巴中", "资阳",
        "阿坝", "甘孜", "凉山",
    ),
    "贵州": (
        "贵阳", "六盘水", "遵义", "安顺", "毕节", "铜仁", "黔西南", "黔东南", "黔南",
    ),
    "云南": (
        "昆明", "曲靖", "玉溪", "保山", "昭通", "丽江", "普洱", "临沧", "楚雄",
        "红河", "文山", "西双版纳", "大理", "德宏", "怒江", "迪庆",
    ),
    "西藏": ("拉萨", "日喀则", "昌都", "林芝", "山南", "那曲", "阿里"),
    "陕西": (
        "西安", "铜川", "宝鸡", "咸阳", "渭南", "延安", "汉中", "榆林", "安康",
        "商洛",
    ),
    "甘肃": (
        "兰州", "嘉峪关", "金昌", "白银", "天水", "武威", "张掖", "平凉", "酒泉",
        "庆阳", "定西", "陇南", "临夏", "甘南",
    ),
    "青海": (
        "西宁", "海东", "海北", "黄南", "果洛", "玉树", "海西",
    ),
    "宁夏": ("银川", "石嘴山", "吴忠", "固原", "中卫"),
    "新疆": (
        "乌鲁木齐", "克拉玛依", "吐鲁番", "哈密", "昌吉", "博尔塔拉", "巴音郭楞",
        "阿克苏", "克孜勒苏", "喀什", "和田", "伊犁", "塔城", "阿勒泰", "石河子",
        "阿拉尔", "图木舒克", "五家渠", "北屯", "铁门关", "双河", "可克达拉", "昆玉",
        "胡杨河", "新星",
    ),
}

_CITY_ALIASES: dict[str, tuple[str, str]] = {
    "蛇口": ("深圳", "广东"),
    "锡林浩特": ("锡林郭勒", "内蒙古"),
    "集宁": ("乌兰察布", "内蒙古"),
    "海拉尔": ("呼伦贝尔", "内蒙古"),
    "满洲里": ("呼伦贝尔", "内蒙古"),
    "库尔勒": ("巴音郭楞", "新疆"),
    "博乐": ("博尔塔拉", "新疆"),
    "伊宁": ("伊犁", "新疆"),
    "奎屯": ("伊犁", "新疆"),
    "格尔木": ("海西", "青海"),
    "德令哈": ("海西", "青海"),
    "义乌": ("金华", "浙江"),
    "慈溪": ("宁波", "浙江"),
    "昆山": ("苏州", "江苏"),
    "江阴": ("无锡", "江苏"),
    "张家港": ("苏州", "江苏"),
    "常熟": ("苏州", "江苏"),
    "太仓": ("苏州", "江苏"),
    "宜兴": ("无锡", "江苏"),
    "晋江": ("泉州", "福建"),
    "石狮": ("泉州", "福建"),
    "福清": ("福州", "福建"),
    "长乐": ("福州", "福建"),
}


def build_city_province_key() -> dict[str, str]:
    mapping: dict[str, str] = {}
    for prov_key, cities in PROVINCE_PREFECTURES.items():
        for city in cities:
            mapping[city] = prov_key
    for alias, (city, prov_key) in _CITY_ALIASES.items():
        mapping[alias] = prov_key
        mapping.setdefault(city, prov_key)
    return mapping


def build_city_to_full_province(province_capitals: dict[str, str]) -> dict[str, str]:
    full_by_key: dict[str, str] = {}
    for full in province_capitals:
        for token in ("壮族自治区", "维吾尔自治区", "回族自治区", "自治区", "省", "市"):
            short = full.replace(token, "")
            if short:
                full_by_key[short] = full
        if full in ("北京市", "上海市", "天津市", "重庆市"):
            full_by_key[full.replace("市", "")] = full
    city_to_prov: dict[str, str] = {}
    for prov_key, cities in PROVINCE_PREFECTURES.items():
        full = full_by_key.get(prov_key)
        if not full:
            continue
        for city in cities:
            city_to_prov[city] = full
    for alias, (city, prov_key) in _CITY_ALIASES.items():
        full = full_by_key.get(prov_key)
        if full:
            city_to_prov[alias] = full
            city_to_prov.setdefault(city, full)
    return city_to_prov
