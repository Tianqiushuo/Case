"""新疆:001 中国南方航空：拆分需求/方案，清除 requirements 内信锐方案污染，附件补全 3 页。"""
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

CASE_KEY = "新疆:001"
SOURCE = "fix:xinjiang_001_csair"
SOURCE_FILE = "inbox/新疆区/【案例-企业】中国南方航空新疆分公司.docx"
SOURCE_COLLECTION = "【案例-企业】中国南方航空新疆分公司"

INTRO = (
    "中国南方航空股份有限公司（China Southern Airlines，简称南航），总部设在广州，"
    "成立于1995年3月25日，以蓝色垂直尾翼镶红色木棉花为公司标志，"
    "是中国运输飞机最多、航线网络最发达、年客运量最大的航空公司。"
    "南航年客运量居亚洲第一、世界第三；机队规模居亚洲第一，世界第四，"
    "是全球第一家同时运营空客A380和波音787的航空公司，"
    "是中国航班最多、航线网络最密集、年客运量最大的民用航空公司。"
    "南航经营包括波音777、747、757、737，空客A330、321、320、319、300、388在内的客货运输机400架。"
    "在亚洲地区主要与大韩航空公司及美国西北航空公司进行全面的共享代码的协议。"
)

REQUIREMENTS = (
    "1. 新疆南航总部根据实际情况部署无线接入点，实现办公大楼的无线覆盖，"
    "会议室等密集区保证无线稳定、持续、安全。员工采用固定账号密码上网，"
    "访客以便捷的临时形式上网；保证上网体验流畅。\n\n"
    "2. 全疆已有的13个支线机场货运部实现无线全覆盖，认证方式按照总部规章制度决定。\n\n"
    "3. 无线网络具备实时监测全疆无线接入点运行状态功能并能够统一运维管理。"
)

SOLUTION_RAW = (
    "针对中国南方航空新疆分公司的实际部署环境与无线网络建设需求，"
    "结合信锐产品自身技术特点，为客户提供了完整解决方案，包括：\n\n"
    "1. 用户安全认证：针对内部员工、访客采用不同认证方式，"
    "内部员工采用802.1x固定账号密码认证登录无线网络，"
    "外来访客人员采用二维码审核认证方式上网。\n"
    "2. 灵活部署无线覆盖：采用本地局域网部署模式，每个支线机场货运部机房旁挂一台无线控制器，"
    "对分拨中心部署吸顶AP实现无线全覆盖，为员工与外来访客提供便捷快速稳定的无线网络。\n"
    "3. 全面安全防护：无线网络利用无线空口加密技术可防钓鱼WiFi、防私接、防DDoS攻击、"
    "防ARP欺骗等，保障总部办公、分拨中心仓储数据安全。\n"
    "4. 简易可视化运维管理：采用「AC+Fit AP」模式，将无线AC旁挂在核心交换机，"
    "通过可视化Web界面对所有AP进行统一管理，"
    "另外也可通过信锐云助手APP实现移动状态下对AP状态查看与运维管理、审计分析。\n"
    "5. 快速上网体验：无线AP具备强大的接入能力，无线AP结合AC实现二三层无缝无感知漫游，"
    "再搭载智能射频、防终端粘滞、智能负载均衡等策略，保障覆盖区域的高速上网体验。"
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
    name = "中国南方航空股份有限公司"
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

    if attachment_key:
        reslice_attachment(
            attachment_key,
            segment_id,
            page_range,
            datetime.now().isoformat(timespec="seconds"),
        )
    else:
        print("skip attachment reslice: no attachment_key")
    print(f"fixed {CASE_KEY} ({customer_name}) page_range={page_range}")


if __name__ == "__main__":
    main()
