#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""scaffold_teardown.py — 建出六板块拆解教程的目录骨架（只建目录，不建空占位文件）。

做的事:
  * 建六大交付板块：
      00-项目认知 / 01-功能全景 / 02-代码架构 / 03-技术栈与环境准备 / 04-渐进式实战 / 05-复盘与面试指南
  * 根目录及每个章节目录、每个实战主题目录均内置同级 assets/（就近放图，正文统一写 assets/<图名>.svg）
  * 建 .work/ 阶段工作区（中间产物，不交付、不进 README、审计会跳过）
  * 可选 --steps 一次建好 04-渐进式实战/NN-<能力主题>/ 与其同级 assets/
  * 注意：04-渐进式实战/ 根目录只放编号主题子目录，严禁散落 00-*.md 文件

用法:
    python scaffold_teardown.py "知识库问答-拆解教程"
    python scaffold_teardown.py ./my-proj-拆解教程 --steps "项目骨架搭建,核心业务闭环"
退出码 0。只依赖标准库。
"""
import argparse
import os
import re
import sys

TOP_DIRS = [
    "00-项目认知",
    "01-功能全景",
    "02-代码架构",
    "03-技术栈与环境准备",
    "04-渐进式实战",
    "05-复盘与面试指南",
]
PRACTICAL_DIR = "04-渐进式实战"
WORK_SUBDIRS = [
    "01-map",
    "02-arch",
    "03-deepdive",
    "freeze",
    "05-authoring",
    "06-review",
]


def resolve_target(arg):
    """A bare name becomes <cwd>/<name>-拆解教程; anything path-like is used as-is."""
    looks_like_path = os.path.isabs(arg) or "/" in arg or "\\" in arg or arg.endswith("/")
    if looks_like_path:
        return os.path.abspath(arg)
    return os.path.abspath(arg if arg.endswith("-拆解教程") else arg + "-拆解教程")


def normalize_steps(raw):
    if not raw:
        return []
    steps = [s.strip().replace("/", "-").replace("\\", "-") for s in raw.split(",") if s.strip()]
    out, used = [], 0
    for s in steps:
        if re.match(r"^\d{1,3}-", s):
            out.append(s)
            used = max(used, int(re.match(r"^(\d+)", s).group(1)))
        else:
            used += 1
            out.append("%02d-%s" % (used, s))
    return out


def main():
    parser = argparse.ArgumentParser(description="拆解教程六板块目录骨架生成器")
    parser.add_argument("target", help="教程目录，或项目名（会自动补 -拆解教程）")
    parser.add_argument("--steps", default="", help="实战主题名，逗号分隔，如 \"项目骨架搭建,核心业务闭环\"")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    root = resolve_target(args.target)
    steps = normalize_steps(args.steps)
    step_dirs = [os.path.join(PRACTICAL_DIR, s) for s in steps]

    wanted = [root, os.path.join(root, "assets")]
    for d in TOP_DIRS:
        wanted.append(os.path.join(root, d))
        if d != PRACTICAL_DIR:
            wanted.append(os.path.join(root, d, "assets"))
    for s in step_dirs:
        wanted.append(os.path.join(root, s))
        wanted.append(os.path.join(root, s, "assets"))
    wanted += [os.path.join(root, ".work")] + [os.path.join(root, ".work", d) for d in WORK_SUBDIRS]

    created = []
    for d in wanted:
        if args.dry_run:
            print("会建:", os.path.relpath(d, root).replace("\\", "/") if d != root else root)
            continue
        if not os.path.isdir(d):
            os.makedirs(d, exist_ok=True)
            created.append(d)

    if args.dry_run:
        return 0

    def rel(p):
        return os.path.relpath(p, root).replace("\\", "/") if p != root else "."

    print("教程目录: %s" % root)
    print("新建目录: %d 个" % len(created))
    for d in created:
        print("  + " + rel(d))

    print("\n目录骨架:")
    print(root.replace("\\", "/"))
    print("   assets/                           (根目录全局配图，如学习路线图)")
    for d in TOP_DIRS:
        if d == PRACTICAL_DIR:
            print("   " + d + "/")
            for s in steps:
                print("     " + s + "/   01-设计认知与流转.md / 02-亮点与难点.md / 03-动手实现与验收.md + assets/")
        else:
            print("   " + d + "/   (+ assets/)")
    print("   .work/                            (中间产物，不交付)")

    if not steps:
        print("\n提示: 实战主题还不确定时，可在 Phase 5 定稿后再用 --steps 补建。")
    print("\nPhase 0 末尾: 建 .work/glossary.md 全局术语表骨架（分组 + 已确定的核心概念）")
    print("下一步: Phase 1 —— 派 senior-engineer 产出 .work/01-map/codemap.md")
    return 0


if __name__ == "__main__":
    sys.exit(main())
