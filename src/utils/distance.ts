import type { SelectedFilters } from '../types/case'

/** 省级行政区中心坐标 [纬度, 经度] */
const PROVINCE_COORDS: Record<string, [number, number]> = {
  北京: [39.9042, 116.4074],
  天津: [39.0842, 117.2009],
  河北: [38.0428, 114.5149],
  山西: [37.8706, 112.5489],
  内蒙古: [40.8424, 111.7519],
  辽宁: [41.8057, 123.4315],
  吉林: [43.8868, 125.3245],
  黑龙江: [45.8038, 126.535],
  上海: [31.2304, 121.4737],
  江苏: [32.0603, 118.7969],
  浙江: [30.2741, 120.1551],
  安徽: [31.8206, 117.2272],
  福建: [26.0745, 119.2965],
  江西: [28.682, 115.8579],
  山东: [36.6512, 117.1201],
  河南: [34.7466, 113.6254],
  湖北: [30.5928, 114.3055],
  湖南: [28.2282, 112.9388],
  广东: [23.1291, 113.2644],
  广西: [22.817, 108.3665],
  海南: [20.044, 110.1999],
  重庆: [29.563, 106.5516],
  四川: [30.5728, 104.0668],
  贵州: [26.647, 106.6302],
  云南: [25.0406, 102.7123],
  西藏: [29.652, 91.1721],
  陕西: [34.3416, 108.9398],
  甘肃: [36.0611, 103.8343],
  青海: [36.6171, 101.7782],
  宁夏: [38.4872, 106.2309],
  新疆: [43.8256, 87.6168],
  香港: [22.3193, 114.1694],
  澳门: [22.1987, 113.5439],
  台湾: [25.033, 121.5654],
}

/** 主要城市坐标，未命中时回退到所属省份中心 */
const CITY_COORDS: Record<string, [number, number]> = {
  北京市: [39.9042, 116.4074],
  天津市: [39.0842, 117.2009],
  上海市: [31.2304, 121.4737],
  重庆市: [29.563, 106.5516],
  广州市: [23.1291, 113.2644],
  深圳市: [22.5431, 114.0579],
  杭州市: [30.2741, 120.1551],
  宁波市: [29.8683, 121.544],
  湖州市: [30.8703, 120.0933],
  南京市: [32.0603, 118.7969],
  苏州市: [31.2989, 120.5853],
  武汉市: [30.5928, 114.3055],
  成都市: [30.5728, 104.0668],
  西安市: [34.3416, 108.9398],
  郑州市: [34.7466, 113.6254],
  青岛市: [36.0671, 120.3826],
  厦门市: [24.4798, 118.0894],
  福州市: [26.0745, 119.2965],
  南宁市: [22.817, 108.3665],
  昆明市: [25.0406, 102.7123],
  贵阳市: [26.647, 106.6302],
  海口市: [20.044, 110.1999],
  乌鲁木齐市: [43.8256, 87.6168],
  哈尔滨市: [45.8038, 126.535],
  太原市: [37.8706, 112.5489],
  合肥市: [31.8206, 117.2272],
  长沙市: [28.2282, 112.9388],
  香港特别行政区: [22.3193, 114.1694],
  澳门特别行政区: [22.1987, 113.5439],
}

const DEFAULT_REFERENCE: [number, number] = [22.5431, 114.0579] // 深圳市

export function getCityCoords(city: string, province: string): [number, number] {
  return CITY_COORDS[city] ?? PROVINCE_COORDS[province] ?? DEFAULT_REFERENCE
}

export function haversineKm(a: [number, number], b: [number, number]): number {
  const toRad = (deg: number) => (deg * Math.PI) / 180
  const [lat1, lon1] = a
  const [lat2, lon2] = b
  const dLat = toRad(lat2 - lat1)
  const dLon = toRad(lon2 - lon1)
  const x =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2
  return 6371 * 2 * Math.atan2(Math.sqrt(x), Math.sqrt(1 - x))
}

/** 距离排序参考点：优先取筛选中的地市，其次省份，默认深圳 */
export function getSortReference(selectedFilters: SelectedFilters): [number, number] {
  if (selectedFilters.cities.size) {
    const city = [...selectedFilters.cities][0]
    return CITY_COORDS[city] ?? DEFAULT_REFERENCE
  }
  if (selectedFilters.provinces.size) {
    const province = [...selectedFilters.provinces][0]
    return PROVINCE_COORDS[province] ?? DEFAULT_REFERENCE
  }
  return DEFAULT_REFERENCE
}

export function caseDistanceKm(
  item: { city: string; province: string },
  reference: [number, number],
): number {
  return haversineKm(getCityCoords(item.city, item.province), reference)
}
