"""云南:013 贵金属检测：简介/需求清洗 + 附件补页 58-60。"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(SCRIPTS))

from app.db.models import CaseAttachment, SalesCase  # noqa: E402
from app.db.session import SessionLocal  # noqa: E402
from case_fix_sync import apply_case_fix, sync_plan_json  # noqa: E402
from sqlalchemy import select  # noqa: E402

SOURCE = "fix:yunnan_013_gold_detection_manual"
CASE_KEY = "云南:013"
PAGE_RANGE = [58, 60]

# 人工校对正文（2026-06-23）
INTRO = (
    "云南黄金矿业集团贵金属检测有限公司,拥有地质实验测试甲级资质,中国合格评定国家认可委员会实验室认可证书(CNAS)、"
    "检验检测机构资质认定证书(CMA)及管理体系认证证书(ISO9001)。连续 15 年通过上海黄金交易所可提供标准金锭检测能力抽查。"
    "荣获“昆明市重点科技服务机构” 称号。开展岩石矿物、贵金属产品、环境检测及技术咨询、技术服务、科技研发经营活动。"
)

SOLUTION = "云南黄金产业园贵金属检测基地（一期）工程项目网络、监控及综合布线系统采购安装"

REQUIREMENTS = (
    "1、访客无法接入互联网、内部无法移动办公: 无线接入已经成为一项基础服务，访客对无线接入的需求越来越强烈。"
    "无法提供无线服务将直接影响访客对单位的第一印象。另外，内部员工不能移动办公，比如会议室笔记本无法接入网络，"
    "会议需要调取的文件和数据必须提前准备，给会议过程造成不便，影响会议质量。\n"
    "2、有线和无线网络管理成本高：需要同时管理有线和无线网络，有线用户和无线用户是分开维护的，"
    "因此需要在两套网络间联动，存在开发接口和对接成本。另外，某些移动 APP 比如：手机 QQ、微信等 IM 类应用；"
    "优酷、搜狐、奇异等视频流媒体类应用会占用员工上网时间，影响员工工作效率，不仅如此，视频流媒体类应用还会会占用单位大量带宽资源，"
    "影响 ERP、邮件、OA 等业务。\n"
    "3、有线和无线网络运维成本高: 有线和无线两套网络管理设备不同，管理界面各异，"
    "配置一个策略需要同时在有线和无线两个管理设备上配置，还要考是否冲突等问题；"
    "一旦出现问题不好排查，问题是出在有线侧还是无线侧不好定位，找到两家原厂服务容易两边推脱，给运维带来很大的难度。\n"
    "4、非法使用随身 Wi-Fi 共享网络，造成网络管理漏洞：单位内部人员经常私自使用价格低廉的随身 Wi-Fi 设备"
    "（360 随身 Wi-Fi、小度随身 Wi-Fi、小米随身Wi-Fi 等）把内部网络共享给移动终端设备，"
    "导致非法移动终端可以随意接入内部网络，给网络管理造成漏洞和安全隐患。\n"
    "5、带宽资源被非关键应用大量占用:内部人员上班时间使用P2P 等软件下载与工作无关的资源、在线观看与工作无关的视频，"
    "导致办公期间带宽严重不足，ERP、邮件、OA、视频会议等系统因为带宽问题响应缓慢，严重影响了工作效率。\n"
    "6、单位人员上班时间使用工作无关的应用：部分内部人员上班时间使用PC 或者移动终端上的购物、聊天、在线游戏等应用，"
    "做些与工作无关的事情，浪费了公司的人力和网络资源。\n"
    "7、存在泄密、网络违法风险：部分内部人员安全和法律意识较差，存在网络泄露机密以及网络发布违法不良言论的风险。\n"
    "8、网络行为溯源缺失：没有互联网上网行为记录措施，一旦发生网络违法或者泄密，没法追溯事件源头，"
    "具有信息安全和信息泄密风险。"
)

FIELDS = {
    "project_scene": INTRO,
    "requirements": REQUIREMENTS,
    "solution": SOLUTION,
    "pain_points": "",
    "page_range": PAGE_RANGE,
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--skip-reslice", action="store_true")
    args = parser.parse_args()
    now = datetime.now().isoformat(timespec="seconds")

    with SessionLocal() as db:
        if args.dry_run:
            db.rollback()
            print(f"Would apply {CASE_KEY}", FIELDS.keys(), "page_range", PAGE_RANGE)
            return

        apply_case_fix(
            db,
            CASE_KEY,
            FIELDS,
            source=SOURCE,
            via_map={**{f: f"{SOURCE}:{f}" for f in FIELDS if f != "page_range"}, "page_range": "attachment_reslice"},
            verify=True,
        )
        db.commit()

    sync_plan_json(CASE_KEY, FIELDS, source=SOURCE, now=now)

    if not args.skip_reslice:
        proc = subprocess.run(
            [sys.executable, str(SCRIPTS / "fix_attachment_reslice_pages.py"), "--case-key", CASE_KEY],
            cwd=ROOT,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        print(proc.stdout)
        if proc.returncode != 0:
            print(proc.stderr)
            raise SystemExit(proc.returncode)

    with SessionLocal() as db:
        row = db.scalar(select(SalesCase).where(SalesCase.case_key == CASE_KEY))
        att = db.scalar(select(CaseAttachment).where(CaseAttachment.attachment_key == row.attachment_key))
        raw = json.loads(row.raw_json) if isinstance(row.raw_json, str) else row.raw_json
        print("verify:", row.case_key)
        print("  project_scene head:", (row.project_scene or "")[:60])
        print("  page_range:", raw.get("page_range"))
        if att:
            print("  attachment pages:", att.page_start, "-", att.page_end, "size", att.file_size)

    out = ROOT / "output" / "attachment_scan" / f"yunnan_013_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps({"case_key": CASE_KEY, "page_range": PAGE_RANGE}, ensure_ascii=False, indent=2), encoding="utf-8")
    print("Applied", CASE_KEY)


if __name__ == "__main__":
    main()
