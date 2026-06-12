const POLLUTION_MARKERS = /银行|烟草|公司|集团|有限|股份|企业|农商|农信/

const PROVINCE_ALIASES: Record<string, string> = {
  北京: '北京',
  北京市: '北京',
  天津: '天津',
  天津市: '天津',
  上海: '上海',
  上海市: '上海',
  重庆: '重庆',
  重庆市: '重庆',
  河北: '河北',
  河北省: '河北',
  山西: '山西',
  山西省: '山西',
  内蒙古: '内蒙古',
  内蒙古自治区: '内蒙古',
  辽宁: '辽宁',
  辽宁省: '辽宁',
  吉林: '吉林',
  吉林省: '吉林',
  黑龙江: '黑龙江',
  黑龙江省: '黑龙江',
  江苏: '江苏',
  江苏省: '江苏',
  浙江: '浙江',
  浙江省: '浙江',
  安徽: '安徽',
  安徽省: '安徽',
  福建: '福建',
  福建省: '福建',
  江西: '江西',
  江西省: '江西',
  山东: '山东',
  山东省: '山东',
  河南: '河南',
  河南省: '河南',
  湖北: '湖北',
  湖北省: '湖北',
  湖南: '湖南',
  湖南省: '湖南',
  广东: '广东',
  广东省: '广东',
  广西: '广西',
  广西壮族自治区: '广西',
  海南: '海南',
  海南省: '海南',
  四川: '四川',
  四川省: '四川',
  贵州: '贵州',
  贵州省: '贵州',
  云南: '云南',
  云南省: '云南',
  西藏: '西藏',
  西藏自治区: '西藏',
  陕西: '陕西',
  陕西省: '陕西',
  甘肃: '甘肃',
  甘肃省: '甘肃',
  青海: '青海',
  青海省: '青海',
  宁夏: '宁夏',
  宁夏回族自治区: '宁夏',
  新疆: '新疆',
  新疆维吾尔自治区: '新疆',
  香港: '香港',
  香港特别行政区: '香港',
  澳门: '澳门',
  澳门特别行政区: '澳门',
  台湾: '台湾',
  台湾省: '台湾',
}

const PROVINCE_KEYS = Object.keys(PROVINCE_ALIASES).sort((a, b) => b.length - a.length)

const CITY_TO_PROVINCE: Record<string, string> = {
  武汉: '湖北',
  长沙: '湖南',
  太原: '山西',
  昆明: '云南',
  南宁: '广西',
  广州: '广东',
  深圳: '广东',
  成都: '四川',
  西安: '陕西',
  南京: '江苏',
  杭州: '浙江',
  合肥: '安徽',
  福州: '福建',
  南昌: '江西',
  济南: '山东',
  郑州: '河南',
  石家庄: '河北',
  沈阳: '辽宁',
  长春: '吉林',
  哈尔滨: '黑龙江',
  呼和浩特: '内蒙古',
  乌鲁木齐: '新疆',
  银川: '宁夏',
  拉萨: '西藏',
  海口: '海南',
  贵阳: '贵州',
  兰州: '甘肃',
}

const CITY_KEYS = Object.keys(CITY_TO_PROVINCE).sort((a, b) => b.length - a.length)

function normalizeProvinceLabel(name: string): string {
  const trimmed = name.trim()
  if (!trimmed) return ''
  if (PROVINCE_ALIASES[trimmed]) return PROVINCE_ALIASES[trimmed]
  for (const key of PROVINCE_KEYS) {
    if (
      trimmed === key ||
      trimmed.startsWith(key) ||
      (key.length >= 3 && trimmed.endsWith(key))
    ) {
      return PROVINCE_ALIASES[key]
    }
  }
  for (const city of CITY_KEYS) {
    if (trimmed === city || trimmed.startsWith(city)) return CITY_TO_PROVINCE[city]
  }
  return trimmed.replace(/(特别行政区|维吾尔自治区|壮族自治区|回族自治区|自治区|省|市)$/u, '')
}

function isPollutedLabel(name: string) {
  return POLLUTION_MARKERS.test(name)
}

/** 合并 API 中污染的地名键，统一为省/直辖市简称 */
export function sanitizeProvinceCities(raw: Record<string, string[]>): Record<string, string[]> {
  const merged = new Map<string, Set<string>>()

  for (const [rawProvince, cities] of Object.entries(raw)) {
    const province = isPollutedLabel(rawProvince) ? normalizeProvinceLabel(rawProvince) : normalizeProvinceLabel(rawProvince)
    if (!province) continue

    if (!merged.has(province)) merged.set(province, new Set())
    const bucket = merged.get(province)!
    for (const city of cities) {
      const cityLabel = city.trim()
      if (cityLabel && !isPollutedLabel(cityLabel)) bucket.add(cityLabel)
    }
  }

  return Object.fromEntries(
    [...merged.entries()]
      .sort(([a], [b]) => a.localeCompare(b, 'zh-CN'))
      .map(([province, cities]) => [province, [...cities].sort((a, b) => a.localeCompare(b, 'zh-CN'))]),
  )
}
