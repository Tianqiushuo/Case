"""新疆:019 泽普金胡杨森林公园：拆分需求/方案，清除 requirements 内信锐方案污染，附件补全 4 页。"""
from __future__ import annotations

import hashlib
import io
import sys
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from sqlalchemy import text

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.session import SessionLocal  # noqa: E402
from app.services.case_content import normalize_display_markdown  # noqa: E402
from app.services.oss_client import upload_pdf_bytes  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402
from standalone_attachment_rules import find_pdf_cache_for_source, full_document_page_range  # noqa: E402

CASE_KEY = "新疆:019"
SOURCE = "fix:xinjiang_019_zeep_jinhuyang"
SOURCE_FILE = "inbox/新疆区/商业/【案例-景区】泽普金胡杨森林公园.docx"
SOURCE_COLLECTION = "【案例-景区】泽普金胡杨森林公园.docx"

INTRO = (
    "泽普金胡杨森林公园，金湖杨国家森林公园位于泽普县西南36公里处亚斯墩林场境内，"
    "坐落在叶尔羌河冲积扇上缘，景区占地面积有4万亩，天然胡杨林面积多达2万亩。"
    "远处是巍巍昆仑山，脚下的叶尔羌河支流奔腾不息，从公园内穿越而过，雪域昆仑和叶尔羌共同孕育了这片神奇的土地。"
    "截至2012年，金湖杨国家森林公园总投资1.23亿元，建成了金湖杨长寿民俗文化村、圣树茶吧、知青大院、"
    "跑马场、游泳池、人工湖、观景台、停车场、电信塔、垂钓园、情人园、湖心亭、游廊、百鸟园、"
    "山鸡循环养殖、游客中心和多功能接待厅等基础设施，"
    "形成了集水上娱乐、民族风情、田园风光、森林生态为一体的观光旅游新格局。"
)

REQUIREMENTS = (
    "金湖杨国家森林公园作为新疆著名的5A级景区，此次无线无线网络覆盖项目需要对景区内的主要景点、"
    "区域进行无线网络全覆盖，以达到游客游览区域无线网络全覆盖的要求，"
    "让游客在享受大自然美好风景的同时，亦可享受到高速、稳定、快捷的互联网接入服务。"
)

SOLUTION_RAW = (
    "针对景区无线网络建设需求及景区的实际情况，信锐整体特色解决方案如下：\n\n"
    "1. 无线全覆盖：对景区的重点区域、通道、室内区域部署了50个室外AP，30个室内AP进行无线全覆盖，"
    "游客在全程游览过程中不会断开重连，实现「一次认证，全域漫游」的效果，保障用户的上网体验。\n"
    "2. 广告营销：游客通过微信认证上网，简单更便捷，同时为景区微信公众号增添粉丝；"
    "通过控制器营销平台向游客推送景区特色商品服务等广告信息，为景区营业收入提供新来源。\n"
    "3. 安全管控：为了满足公安部82号令要求，要求无线控制器支持行为审计功能，"
    "可实现记录用户访问互联网应用（门户网站、BBS论坛发帖内容、邮箱正文内容及附件）"
    "及内网应用（内网BBS、内网服务器），并要求记录访问的用户名、IP地址、终端MAC地址、时间。\n"
    "4. 客流分析：通过无线网络，可以分析景区客流情况变化，在后台提供直观折线图可分区域、"
    "分时间查看总客流量、新到景区用户数、二次游览率、驻留时长等。\n"
    "5. 硬件可靠性：由于景区海拔较高，冬季以及部分春秋季节山上温度较低，常有积雪天气出现，"
    "因此要求AP设备具有较高的防水防尘等级以及适宜温度区间。"
    "信锐技术全线室外AP均具有IP68防水防尘等级，同时在-40℃~70℃的环境温度区间内均可正常工作。"
)

VIA_MAP = {
    "project_scene": "manual_guidance:intro",
    "requirements": "manual_guidance:needs",
    "solution": "manual_mineru_restore:solution",
    "pain_points": "manual_guidance:value",
    "page_range": "attachment_reslice",
}


def _extract_pages(pdf: Path, page_range: list[int]) -> bytes:
    reader = PdfReader(str(pdf))
    start, end = int(page_range[0]), int(page_range[1])
    writer = PdfWriter()
    for pn in range(start, end + 1):
        writer.add_page(reader.pages[pn - 1])
    buf = io.BytesIO()
    writer.write(buf)
    return buf.getvalue()


def reslice_attachment(
    attachment_key: str,
    segment_id: int | None,
    page_range: list[int],
    now: str,
) -> None:
    pdf = find_pdf_cache_for_source(SOURCE_FILE, SOURCE_COLLECTION)
    if not pdf:
        raise RuntimeError(f"pdf_cache_miss for {CASE_KEY}")
    data = _extract_pages(pdf, page_range)
    if not attachment_key:
        raise RuntimeError(f"{CASE_KEY} missing attachment_key")
    oss_path, storage_path = upload_pdf_bytes(
        data, f"{CASE_KEY.replace(':', '_')}.pdf"
    )
    sha = hashlib.sha256(data).hexdigest()
    db = SessionLocal()
    db.execute(
        text(
            """
            UPDATE case_attachments
            SET oss_path=:oss, storage_path=:sp, file_size=:sz, sha256=:sha,
                page_start=:ps, page_end=:pe, updated_at=:at
            WHERE attachment_key=:key
            """
        ),
        {
            "oss": oss_path,
            "sp": storage_path,
            "sz": len(data),
            "sha": sha,
            "ps": page_range[0],
            "pe": page_range[1],
            "at": datetime.fromisoformat(now),
            "key": attachment_key,
        },
    )
    if segment_id:
        db.execute(
            text(
                "UPDATE case_segments SET page_start=:ps, page_end=:pe WHERE id=:sid"
            ),
            {"ps": page_range[0], "pe": page_range[1], "sid": segment_id},
        )
    db.commit()
    db.close()
    print(
        f"attachment resliced {page_range} pages={len(PdfReader(io.BytesIO(data)).pages)}"
    )


def main() -> None:
    pdf = find_pdf_cache_for_source(SOURCE_FILE, SOURCE_COLLECTION)
    if not pdf:
        raise SystemExit("pdf cache not found")
    page_range = full_document_page_range(pdf)
    name = "泽普金胡杨森林公园"
    solution = normalize_display_markdown(SOLUTION_RAW, name) or SOLUTION_RAW

    with SessionLocal() as db:
        row = apply_case_fix(
            db,
            CASE_KEY,
            {
                "project_scene": INTRO,
                "requirements": REQUIREMENTS,
                "solution": solution,
                "pain_points": "",
                "page_range": page_range,
            },
            source=SOURCE,
            via_map=VIA_MAP,
        )
        attachment_key = row.attachment_key
        customer_name = row.customer_name
        seg_row = db.execute(
            text("SELECT segment_id FROM sales_cases WHERE case_key=:ck"),
            {"ck": CASE_KEY},
        ).fetchone()
        segment_id = int(seg_row[0]) if seg_row and seg_row[0] else None
        db.commit()

    reslice_attachment(
        attachment_key,
        segment_id,
        page_range,
        datetime.now().isoformat(timespec="seconds"),
    )
    print(f"fixed {CASE_KEY} ({customer_name}) page_range={page_range}")


if __name__ == "__main__":
    main()
