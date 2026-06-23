"""总部:089 中央和国家机关党校：去冗余正文、拆分需求/方案/价值，附件补全 4 页。"""
from __future__ import annotations

import hashlib
import io
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from pypdf import PdfReader, PdfWriter
from sqlalchemy import select, text

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.models import SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from app.services.case_content import normalize_display_markdown  # noqa: E402
from app.services.oss_client import upload_pdf_bytes  # noqa: E402
from case_fix_sync import apply_case_fix  # noqa: E402
from standalone_attachment_rules import find_pdf_cache_for_source, full_document_page_range  # noqa: E402

CASE_KEY = "总部:089"
SOURCE = "fix:zongbu_089_zhongyang_dangxiao"
SOURCE_FILE = "inbox/总部区/【政府·机关】中共中央党校中央直属机关分校.doc"
SOURCE_COLLECTION = "【政府·机关】中共中央党校中央直属机关分校"

INTRO = (
    "中共中央党校中央直属机关分校是受中直工委和中央党校双重领导。"
    "校区位于北京北部军都山下，于2010年12月建成正式投入使用，占地89亩，建筑面积近4万平方米，校区范围较大。"
    "主要任务是培训轮训中直机关40个部委局、处级党员领导干部。"
    "中直党校坚持「以人为本，把学员当学员，把学员当朋友，把学员当亲人」的办学理念和"
    "「教学优先，学员为先，服务在先」的工作思路，按照中央党校「一个中心，四个方面」教学布局，"
    "通过多领域、多层次、多渠道、多形式、多平台的立体化教学模式，"
    "帮助学员提高理论素养、拓宽世界眼光、培养战略思维、锤炼党性修养。"
)

REQUIREMENTS = (
    "近年来，随着无线接入的普及，有线网络只能提供固定而有限的网络信息点，"
    "已无法满足中直党校师生随时随地共享教育网络资源的需要。"
    "运用信息化手段，在提供便捷安全的网络接入同时，有效的通过网络手段，"
    "传达和学习党的先进理论，是无线局域网建设的首要需求。"
)

SOLUTION_RAW = (
    "针对信锐无线技术对中直党校的需求建设设计了一套完善的解决方案，方案包括：\n\n"
    "1. 采用无线控制器AC加无线AP的模式，并且无线AP采用POE供电模式\n"
    "2. 具体网络设计：在核心交换机/无线汇聚交换机上旁挂无线控制器，控制分布AP点，"
    "系统管理可以通过使用笔记本或其他WiFi终端通过AP连接到项目的WLAN-Wifi网络中，"
    "作为无线控制器，对FIT AP进行统一的智能管理\n"
    "3. 教室区域采用室内AP吸顶或放装，重点宿舍楼及相关领导办公室区域采用室内吊顶AP安装；"
    "校园区域采用室外AP进行覆盖\n"
    "4. 通过无线控制器的RF扫描探测热点地区的钓鱼 AP，可以及时排除其他AP存在的干扰，"
    "保障AP的稳定运行\n"
    "5. 在网络管理方面，网管可以只通过管理无线控制器设备就可以达到控制AP的效果，"
    "同时使用信锐云助手app实现随身随地的网络运维管理"
)

VALUE = (
    "信锐无线为中直党校构建了一个全新的无线网络系统，不仅保证了用户的上网体验，"
    "而且全方面的保证了机关无线网络的安全性，满足党政机关的各项建设标准和实施要求。\n\n"
    "在安全性上，通过信锐技术独有的无线安全应用层安全管控功能，"
    "做到了对无线局域网内所有用户的上网信息安全监管和留痕追溯，"
    "符合公安部网络安全监管要求，从根源上杜绝了网络安全隐患。\n\n"
    "在无线价值上，通过微信认证和短信认证方式，提供了便捷的网络接入手段。"
    "基于WEB的认证方式，使得党政学习专题可在用户认证过程中实时传达，"
    "有效促进了在培人员的学习积极性。\n\n"
    "基于网络的基本架构和未来的拓展性考虑，本次的无线局域网建设项目采用目前主流的"
    "无线控制器+瘦AP的架构，实现了对整个校区室内和室外的无缝覆盖，"
    "为员工和领导提供随时随地可接入的高速网络，且认证方式具有安全性和便捷性，"
    "同时又能够实现对无线网络的灵活管理配置，提高网络维护效率。"
)

VIA_MAP = {
    "project_scene": "manual_guidance:intro",
    "requirements": "manual_guidance:needs",
    "solution": "manual_mineru_restore:solution",
    "pain_points": "manual_guidance:value",
    "industry_major": "manual_guidance:industry",
    "industry_minor": "manual_guidance:industry",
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
    print(f"attachment resliced {page_range} pages={len(PdfReader(io.BytesIO(data)).pages)}")


def main() -> None:
    pdf = find_pdf_cache_for_source(SOURCE_FILE, SOURCE_COLLECTION)
    if not pdf:
        raise SystemExit("pdf cache not found")
    page_range = full_document_page_range(pdf)
    name = "中央和国家机关党校(中央党校中央和国家机关分校)"
    solution = normalize_display_markdown(SOLUTION_RAW, name) or SOLUTION_RAW

    with SessionLocal() as db:
        row = apply_case_fix(
            db,
            CASE_KEY,
            {
                "project_scene": INTRO,
                "requirements": REQUIREMENTS,
                "solution": solution,
                "pain_points": VALUE,
                "industry_major": "政府",
                "industry_minor": "机关",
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
