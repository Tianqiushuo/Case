# 案例查询 API 规格（供前后端对齐）

## 1. POST /api/cases/search

**作用**：替代前端 mock 数据，完成筛选、自然语言检索、排序、分页。

**请求体**：

```json
{
  "query": "超过1000个以上AP的金融案例有哪些？",
  "query_active": true,
  "type": "standard",
  "filters": {
    "provinces": ["浙江"],
    "cities": ["杭州市"],
    "industry": ["金融"],
    "product": ["NAP"],
    "scale": ["1000个以上"]
  },
  "sort": "按照规模排序",
  "page": 1,
  "page_size": 10,
  "sort_reference": { "lat": 30.27, "lng": 120.15 }
}
```

| 字段 | 说明 |
|------|------|
| `type` | `standard` / `nonstandard`，对应 Tab |
| `sort` | `按照规模排序` / `按照距离排序` |
| `sort_reference` | 距离排序参考点；不传则按已选城市→省份→深圳 |

**响应**：`items[]`、`total`、`page`、`page_count`、`meta.resultMeta`

---

## 2. GET /api/cases/{id}

**作用**：标准案例详情抽屉、PDF 导出。

**响应字段**：`name`、`industry`、`product`、`scale_number`、`summary`、`requirements`、`solution`、`value`、`tags`、`source` 等。

---

## 3. GET /api/taxonomy/filters

**作用**：动态加载筛选树（省市区、行业、产品线）。

**响应**：

```json
{
  "areas": { "浙江": ["杭州市", "宁波市"] },
  "industries": [{ "label": "金融", "children": ["银行", "证券"] }],
  "products": ["NAP", "NAC"],
  "scale_options": ["100个以下", "100-500个", "500-1000个", "1000个以上"]
}
```

---

## 4. 待扩展（后续可按页面模块补充）

| 路径 | 作用 |
|------|------|
| `GET /api/cases/{id}/attachment/pdf?disposition=inline` | 在线预览配套 PDF | 详情抽屉「查看原始资料」 |
| `GET /api/cases/{id}/attachment/pdf?disposition=attachment` | 下载配套 PDF | 详情抽屉「分享」 |
| `POST /api/cases/adhoc/generate` | 按需生成非标准案例 |

---

## 5. 前端配置

`dw_web/.env.development`：

```
VITE_API_BASE_URL=http://127.0.0.1:8001
```
