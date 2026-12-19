#!/usr/bin/env python3
"""Synchronize the portable feature index from the local detailed fact map."""
import argparse
import hashlib
import json
import re
from pathlib import Path

START = "<!-- feature-index:start -->"
END = "<!-- feature-index:end -->"
SECTIONS = [
    ("admin", "管理端", "用公司或获准操作员身份，从账户管理、即时注单、报表、设置或系统日志进入。"),
    ("agent", "代理端", "用指定层级进入账户、报表、监控、日志或跟投。记录上级、下级及受限角色，分别验证。"),
    ("member-pc", "会员 PC", "从会员首页进入玩法、下注状况、历史、开奖、设置或个人中心。"),
    ("member-h5", "会员 H5", "在合成会员下分别从布局 A 和 B 进入游戏、快选、注单、方式投或个人中心。"),
    ("shared", "跨端链路", "按同角色、同条件和共同业务键选取证据，留存各端入口和读源。"),
]


def read_features(source):
    records = []
    for line in source.read_text(encoding="utf-8").splitlines():
        if not re.match(r"^\| [1-5]\.\d+ +\|", line):
            continue
        cells = [cell.strip() for cell in line.split("|")[1:-1]]
        if len(cells) != 6:
            raise ValueError(f"功能 {cells[0]} 的列数应为 6")
        issues = list(dict.fromkeys(re.findall(r"(?<![\d.])(?:RIZ-)?(1\d{3})(?!\d)", cells[5])))
        records.append({"id": cells[0], "name": cells[1], "issues": issues})
    ids = [row["id"] for row in records]
    if not ids or len(ids) != len(set(ids)):
        raise ValueError("功能编号为空或存在重复")
    for section in range(1, 6):
        numbers = [int(key.split(".")[1]) for key in ids if key.startswith(f"{section}.")]
        if not numbers or sorted(numbers) != list(range(1, len(numbers) + 1)):
            raise ValueError(f"第 {section} 组编号缺失或不连续")
    return records


def render_index(records):
    serialized = json.dumps(records, ensure_ascii=False, separators=(",", ":"))
    digest = hashlib.sha256(serialized.encode()).hexdigest()
    lines = [START, f"<!-- feature-index:count={len(records)} sha256={digest} -->", ""]
    for number, (anchor, title, description) in enumerate(SECTIONS, start=1):
        rows = [row for row in records if row["id"].startswith(f"{number}.")]
        lines.extend([
            f'<a id="{anchor}"></a>', "", f"### {title}（{len(rows)} 项）", "",
            description, "", "| 编号 | 功能 | 关联工单 |", "| --- | --- | --- |",
        ])
        for row in rows:
            key = row["id"]
            links = "、".join(
                f"[RIZ-{issue}](https://linear.app/rizhibaocuo/issue/RIZ-{issue})"
                for issue in row["issues"]
            )
            lines.append(
                f'| <a id="fn-{key.replace(".", "-")}"></a>{key} | {row["name"]} | '
                f'{links or "见牵头功能映射"} |'
            )
        lines.append("")
    lines.append(END)
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path, help="本地牵头事实映射路径")
    parser.add_argument("--output", type=Path, default=Path(__file__).resolve().parents[1] / "docs/design/feature-map.md")
    parser.add_argument("--check", action="store_true", help="只核对，不修改")
    args = parser.parse_args()
    try:
        records = read_features(args.source)
        content = args.output.read_text(encoding="utf-8")
        if content.count(START) != 1 or content.count(END) != 1:
            raise ValueError("功能索引标记应各有一处")
        start = content.index(START)
        end = content.index(END) + len(END)
        updated = content[:start] + render_index(records) + content[end:]
        if args.check and updated != content:
            parser.exit(1, "功能索引已偏离事实映射，请用相同参数去掉 --check 同步后复核差异。\n")
        if not args.check:
            args.output.write_text(updated, encoding="utf-8")
        print(f"功能索引 {'一致' if args.check else '已同步'}，共 {len(records)} 项")
    except (OSError, ValueError) as error:
        parser.exit(2, f"功能索引处理失败，{error}\n")


if __name__ == "__main__":
    main()
