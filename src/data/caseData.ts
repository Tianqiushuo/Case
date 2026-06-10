import type { CaseItem, DetailedCaseSeed } from '../types/case'
import { approximateScale } from '../utils/caseUtils'

type BaseCaseSeed = [string, string, string, string, string, number, string, string]

const originalBaseCases: BaseCaseSeed[] = [
  ['招商银行重庆分行', '重庆', '重庆市', '金融 / 银行', '无线AP / AP-高密', 1280, '个AP', '区域标杆'],
  ['成都高新电子制造园', '四川', '成都市', '制造业 / 高端电子制造', '交换机 / S系列', 760, '个网络点位', '集团客户'],
  ['华南某连锁医院', '广东', '深圳市', '医疗健康 / 专科医院', '无线AP / AP-高密', 420, '个AP', '潜力客户'],
  ['南京文旅综合体', '江苏', '南京市', '文旅商业 / 商业综合体', 'AI客流分析 / 标准版', 1100, '个终端容量', '头部客户'],
  ['西南城商行网点改造', '重庆', '重庆市', '金融 / 城商行', 'AC控制器 / AC系列', 300, '个网点设备', '区域标杆'],
  ['北京政务云服务中心', '北京', '北京市', '政府与公共服务 / 政务大厅', '准入认证 / NAC', 980, '个终端', '头部客户'],
  ['上海证券数据办公区', '上海', '上海市', '金融 / 证券保险', '交换机 / PoE系列', 1500, '个端口', '头部客户'],
  ['杭州未来科技城高校', '浙江', '杭州市', '教育科研 / 高校', '云管平台 / SaaS版', 2600, '个AP', '集团客户'],
  ['苏州新能源工厂', '江苏', '苏州市', '制造业 / 新能源', '终端识别 / IoT探针', 880, '个工位终端', '集团客户'],
  ['广州汽车零部件集团', '广东', '广州市', '制造业 / 汽车零部件', '核心交换 / C系列', 1900, '个网络点位', '头部客户'],
  ['武汉三甲医院新院区', '湖北', '武汉市', '医疗健康 / 三甲医院', '无线AP / AP-高密', 1350, '个AP', '区域标杆'],
  ['青岛啤酒园区访客网', '山东', '青岛市', '制造业 / 食品饮料', '访客系统 / Portal', 6, '个园区入口', '头部客户'],
  ['天津港物流调度中心', '天津', '天津市', '政府与公共服务 / 园区管委会', '园区网关 / G系列', 720, '个接入点', '区域标杆'],
  ['西安职业院校智慧校园', '陕西', '西安市', '教育科研 / 职业院校', 'AI运维助手 / 企业版', 2100, '个终端', '区域标杆'],
  ['郑州农商行营业网点', '河南', '郑州市', '金融 / 农商行', '安全网关 / SG系列', 560, '台设备', '区域标杆'],
  ['长沙商业广场客流分析', '湖南', '长沙市', '文旅商业 / 商业综合体', 'AI客流分析 / 标准版', 36, '个重点区域', '潜力客户'],
  ['厦门会展中心无线改造', '福建', '厦门市', '文旅商业 / 会展中心', '无线AP / 室外型', 680, '个AP', '区域标杆'],
  ['合肥科研院所准入改造', '安徽', '合肥市', '教育科研 / 科研院所', '准入认证 / NAC', 900, '台终端', '集团客户'],
  ['昆明文旅景区游客网络', '云南', '昆明市', '文旅商业 / 景区', '无线AP / 室外型', 1200, '个并发容量', '区域标杆'],
  ['南宁医共体网络统一纳管', '广西', '南宁市', '医疗健康 / 医共体', '云管平台 / SaaS版', 18, '家成员单位', '区域标杆'],
  ['太原装备制造基地', '山西', '太原市', '制造业 / 装备制造', '交换机 / S系列', 1040, '个点位', '集团客户'],
  ['哈尔滨中小学集团校', '黑龙江', '哈尔滨市', '教育科研 / 中小学', 'AC控制器 / AC系列', 520, '个AP', '区域标杆'],
  ['乌鲁木齐能源企业办公网', '新疆', '乌鲁木齐市', '制造业 / 新能源', '安全网关 / SG系列', 260, '台终端', '潜力客户'],
  ['贵阳公安业务大厅', '贵州', '贵阳市', '政府与公共服务 / 公安司法', '终端识别 / IoT探针', 640, '个终端', '区域标杆'],
  ['海口酒店集团无线体验', '海南', '海口市', '文旅商业 / 酒店', '无线AP / AP-高密', 860, '个AP', '集团客户'],
]

const originalCaseSuffix = ['一期', '二期', '扩容', '样板', '标杆', '复盘', '升级', '复制', '重点', '年度']

const originalCases: CaseItem[] = Array.from({ length: 50 }, (_, index) => {
  const seed = originalBaseCases[index % originalBaseCases.length]
  const id = index + 1
  const isNonstandard = id % 6 === 0 || id % 11 === 0
  const scaleNumber = seed[5] + Math.floor(index / originalBaseCases.length) * 180
  const scaleDisplay = approximateScale(scaleNumber)
  return {
    id,
    name: index < originalBaseCases.length ? seed[0] : `${seed[0]}${originalCaseSuffix[index % originalCaseSuffix.length]}`,
    type: isNonstandard ? 'nonstandard' : 'standard',
    province: seed[1],
    city: seed[2],
    industry: seed[3],
    product: seed[4],
    scaleNumber,
    scale: `${scaleNumber}${seed[6]}`,
    scaleDisplay,
    fame: seed[7],
    imageReady: !isNonstandard,
    summary: isNonstandard
      ? `线索记录：客户关注${seed[4]}在${seed[3]}场景中的落地，当前只有需求描述和规模信息。`
      : `该客户属于${seed[3]}典型场景，围绕${seed[4]}完成网络能力建设，项目规模约为${scaleDisplay}。`,
    value: isNonstandard
      ? '当前作为非标准案例保留，等待补充客户背景、实施过程和效果数据后升级为标准案例。'
      : '通过统一设计、分批实施和集中运维，降低多点位管理复杂度，并沉淀可复用行业案例素材。',
    tags: isNonstandard
      ? ['非标准', '线索记录', seed[3].split(' / ')[0]]
      : ['标准案例', seed[4].split(' / ')[0], seed[3].split(' / ')[0], '可生成图片'],
    source: isNonstandard ? '订单线索明细' : '演示样例',
    updatedAt: `2026-05-${String((id % 28) + 1).padStart(2, '0')}`,
  }
})

const detailedCases: DetailedCaseSeed[] = [
  {
    name: '杭州师范大学附属医院',
    city: '杭州市',
    hospitalType: '三甲综合医院',
    product: '核心交换组网、内网零漫游、外网WiFi7覆盖',
    scale: '全院无线覆盖',
    scaleNumber: 1200,
    imagePath: 'assets/zhejiang-medical-page-06.png',
    projectBackground:
      '杭州师范大学附属医院（杭州市第二人民医院）是一所融医疗、教学、科研、预防保健为一体的浙江省三级甲等综合医院，始建于1949年。',
    requirements:
      '全院门诊楼、住院楼、室内区域及室外区域需要无线覆盖；医护终端在不同场所移动时要快速、平滑漫游；内外网需要安全准入策略；无线 AP 需要一体化管控。',
    solution:
      '采用核心交换组网，建设高端核心交换机、全光汇聚和 PoE 接入；通过 AP 虚拟化技术将医院内网模拟成一个 AP，实现内网零漫游覆盖；外网使用 WiFi7 高密 AP 覆盖门诊、急诊等高密场景。',
    value: '实现双网同时覆盖、网络运维智感2.0、物联网扩展和安全合规，降低漫游丢包风险并提升医疗业务网络稳定性。',
  },
  {
    name: '德清县中医院',
    city: '湖州市',
    hospitalType: '二级甲等中医医院',
    product: '40G骨干、WiFi7、智联星零漫游',
    scale: '核定床位250张 / 开放床位286张',
    scaleNumber: 286,
    imagePath: 'assets/zhejiang-medical-page-07.png',
    projectBackground:
      '德清县中医院创建于1980年，是集中医药医疗、康复、预防、保健、教育、科研为一体的二级甲等中医医院。',
    requirements:
      '医院需要建设高速、稳定的有线和无线网络，满足未来十年信息化发展和扩展；网络需要统一运维管理，并满足网络安全合规要求。',
    solution:
      '采用40G骨干、万兆到接入、千兆到桌面的三层网络架构，核心双机堆叠，全 WiFi7 无线覆盖；住院部部署零漫游智联星方案，实现内外网隔离和终端移动不丢包。',
    value: '通过 Web 界面统管、网络质量自主检测、非法流量识别阻断和物联网协议扩展，提升网络稳定性、安全性和运维效率。',
  },
  {
    name: '杭州市中医院',
    city: '杭州市',
    hospitalType: '三甲中医院',
    product: '智联星零漫游、物联网扩展、SDN管理',
    scale: '三大院区 / 开放床位1560张',
    scaleNumber: 1560,
    imagePath: 'assets/zhejiang-medical-page-08.png',
    projectBackground:
      '杭州市中医院创建于1952年，是华东地区较早建立的中医医院之一，现有武林、丁桥、淳安三大院区以及国医馆、制剂中心。',
    requirements:
      '病区需要全覆盖、零漫游的无线网络，移动护理 PDA 等业务需要连续不中断；医院还需要兼顾网络安全、物联网扩展和统一运维管理。',
    solution:
      '采用智联星方案实现信号入室全覆盖，将中心基站 AP 下的智分模块和天线虚拟成一个大 AP；配合接入认证、权限管控、上网行为审计、无线安全防御和 SDN 可视化管理。',
    value: '实现病区全覆盖、零漫游，提升移动护理体验；支持物联网灵活扩展，降低未来重复布线和扩展成本，并提升运维人员排障效率。',
  },
  {
    name: '宁波市第六医院',
    city: '宁波市',
    hospitalType: '三甲骨科医院',
    product: '智联星零漫游、物联网扩展、可视化运维',
    scale: '开放床位900张',
    scaleNumber: 900,
    imagePath: 'assets/zhejiang-medical-page-09.png',
    projectBackground:
      '宁波市第六医院创建于2001年，是集医疗、教学、科研、康复、预防、保健为一体的三级甲等骨科医院。',
    requirements:
      '医院存在住院病区零漫游、内外网物理隔离、物联网应用扩展和可视化极简运维需求，移动护理和移动查房等业务要求连续不中断。',
    solution:
      '采用移动医护零漫游馈线方案，一颗基站 AP 最大覆盖64个病房；通过 VLAN 内用户隔离、东西向流量安全、准入控制和物联网网关扩展实现 Wi-Fi+IoT 一体化部署。',
    value: '保障移动医护业务不中断，提升医护人员使用体验；降低物联网建设成本，并通过多维度智能感知提升网络运维效率。',
  },
  {
    name: '宁波市眼科医院',
    city: '宁波市',
    hospitalType: '三级眼科医院',
    product: 'WiFi6无线改造、准入认证、统一管理',
    scale: '开放床位150张',
    scaleNumber: 150,
    imagePath: 'assets/zhejiang-medical-page-10.png',
    projectBackground:
      '宁波市眼科医院为温州医科大学宁波市眼科医院、宁波市红十字眼科医院，年手术量及门诊总量位于浙江省眼科前三位。',
    requirements:
      '医院需要将内外网无线网络从 WiFi4 升级到 WiFi6，满足 PAS、HIS 等服务器及移动终端访问；同时要实现有线内外网准入实名和上网行为管理。',
    solution:
      '建设零漫游无线网络，配套准入机制、统一管理和业务感知能力，支持无线 AP 灾备逃生、无线漫游优化、黑洞补偿、射频自动优化和可视化管理。',
    value: '提升医护人员使用体验和医护效率，保障业务终端安全接入，并通过统一管理平台降低大量网络设备的运维复杂度。',
  },
  {
    name: '宁波市第六医院 IPSIP动环感知',
    city: '宁波市',
    hospitalType: '三甲骨科医院',
    product: 'IPSIP基础设施物理安全感知平台',
    scale: '中心机房动环感知',
    scaleNumber: 470,
    imagePath: 'assets/zhejiang-medical-page-11.png',
    projectBackground:
      '宁波市第六医院扩建工程总投资6.03亿元，新增床位470张，对机房动力、环境和安防状态可视化提出要求。',
    requirements:
      '医院需要对蓄电池、UPS、精密空调、温湿度、烟感、漏水、市电等状态统一监测，并支持及时告警和直观运维。',
    solution:
      '在中心机房部署 IPSIP 基础设施物理安全感知平台，对动力系统、环境系统、安防系统统一监测；采用3D建模和数字孪生呈现物理安全状态，并通过 Web、APP、微信、语音、声光、云守护等方式告警。',
    value: '实现机房动环感知更全面、运维更直观、告警及时送达，帮助信息科实时掌握物理安全状态。',
  },
]

const landingCases: [string, string, string, string][] = [
  ['浙江省肿瘤医院', '浙江', '杭州市', '三甲'],
  ['浙江省荣军医院', '浙江', '嘉兴市', '三级'],
  ['瑞安中医院', '浙江', '温州市', '三级'],
  ['瑞安妇幼保健院', '浙江', '温州市', '三级'],
  ['龙泉中医院', '浙江', '丽水市', '三级'],
  ['北京大学深圳医院', '广东', '深圳市', '三甲'],
  ['广西医科大学第一附属医院', '广西', '南宁市', '三甲'],
  ['华中科技大学附属协和医院', '湖北', '武汉市', '三甲'],
  ['四川大学华西第四医院', '四川', '成都市', '三甲'],
  ['北京大学第三医院', '北京', '北京市', '三甲'],
  ['上海交大附属第九人民医院', '上海', '上海市', '三甲'],
  ['复旦大学附属中山医院', '上海', '上海市', '三甲'],
  ['复旦大学附属妇产科医院', '上海', '上海市', '三甲'],
  ['中山大学孙逸仙纪念医院', '广东', '广州市', '三甲'],
  ['广东省妇幼保健院', '广东', '广州市', '三甲'],
  ['中南大学湘雅二医院', '湖南', '长沙市', '三甲'],
  ['山东大学第二医院', '山东', '济南市', '三甲'],
  ['浙江大学医学院附属第一医院', '浙江', '杭州市', '三甲'],
  ['解放军联勤保障部队第903医院', '浙江', '杭州市', '三甲'],
  ['武汉市第三医院', '湖北', '武汉市', '三甲'],
  ['南方医科大学南方医院', '广东', '广州市', '三甲'],
  ['广东省第二人民医院', '广东', '广州市', '三甲'],
  ['中山大学附属第七医院', '广东', '深圳市', '三甲'],
  ['广西医科大学附属第一医院', '广西', '南宁市', '三甲'],
  ['郑州市中心医院', '河南', '郑州市', '三甲'],
  ['郑州大学第三附属医院', '河南', '郑州市', '三甲'],
  ['河南省中医院北院区', '河南', '郑州市', '三甲'],
  ['开封市中医院', '河南', '开封市', '三甲'],
  ['新乡第一附属医院', '河南', '新乡市', '三甲'],
  ['阜外华中心血管病医院', '河南', '郑州市', '三甲'],
  ['焦作市妇幼保健院', '河南', '焦作市', '三甲'],
  ['河南省儿童医院', '河南', '郑州市', '三甲'],
  ['天津市第四中心医院', '天津', '天津市', '三甲'],
  ['济南市第四人民医院', '山东', '济南市', '三甲'],
  ['河北医科大学第四医院', '河北', '石家庄市', '三甲'],
  ['河北医科大学第二医院', '河北', '石家庄市', '三甲'],
  ['陕西省西安中医脑病医院', '陕西', '西安市', '三甲'],
  ['山东第一医科大学第一附属医院', '山东', '济南市', '三甲'],
  ['福建莆田医学院附属医院', '福建', '莆田市', '三甲'],
]

export const cases: CaseItem[] = [
  ...originalCases,
  ...detailedCases.map((item, index) => ({
    id: originalCases.length + index + 1,
    name: item.name,
    type: 'standard' as const,
    province: '浙江',
    city: item.city,
    industry: `医疗健康 / ${item.hospitalType}`,
    product: item.product,
    scaleNumber: item.scaleNumber,
    scale: item.scale,
    scaleDisplay: approximateScale(item.scaleNumber, item.scale),
    fame: item.hospitalType.includes('三甲') ? '头部客户' : '区域标杆',
    imageReady: true,
    summary: item.projectBackground,
    projectBackground: item.projectBackground,
    requirements: item.requirements,
    solution: item.solution,
    imagePath: item.imagePath,
    value: item.value,
    tags: ['浙江医疗案例集', item.hospitalType, item.product.split('、')[0], '标准案例'],
    source: '浙江医疗案例集V2.0',
    updatedAt: '2026-06-04',
  })),
  ...landingCases.map((item, index) => ({
    id: originalCases.length + detailedCases.length + index + 1,
    name: item[0],
    type: 'nonstandard' as const,
    province: item[1],
    city: item[2],
    industry: `医疗健康 / ${item[3]}医院`,
    product: '医疗行业网络与物联网方案',
    scaleNumber: item[3] === '三甲' ? 300 : 100,
    scale: item[3],
    scaleDisplay: item[3] === '三甲' ? '300+' : '100+',
    fame: item[3] === '三甲' ? '头部客户' : '区域标杆',
    imageReady: false,
    summary: '《浙江医疗案例集V2.0》落地案例名单收录客户，PDF 中仅提供客户名称和医院类型。',
    value: '仅作为基础客户线索展示，缺少项目背景、需求分析、解决方案和方案价值等标准案例内容。',
    tags: ['非标准', '落地名单', item[3], '医疗健康'],
    source: '浙江医疗案例集V2.0落地案例名单',
    updatedAt: '2026-06-04',
  })),
]
