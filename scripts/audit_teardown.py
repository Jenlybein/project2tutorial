#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""audit_teardown.py — 拆解教程交付物的机械审计。

两层检查：

**文件系统层**：断链、配图可达与同级 assets/ 归属、三大核心板块（01-功能全景 / 02-代码架构 /
04-渐进式实战/*/01-设计认知与流转）每篇必配有效 SVG、alt 是否说清内容、SVG XML 合法性、
SVG 图文均衡体检（字数密度、最小字号、禁止竖排文字）、Mermaid / 字符画 / 正文 SVG 源码、
README 导航覆盖、孤立或空置配图目录、04-渐进式实战/ 根目录禁散落 .md 与实战三篇制完整性。

**文本层**：唯一 H1、标题零数字/零冒号/零副标题红线、01-功能全景与实战 01/02 禁真实代码文件路径指引、
03-动手实现与验收源码实质度（禁退化为纯命令行验收单）、源码 :行号与 .work/ 底稿泄露、
标题层级跳跃、连续重复行、自链接、全角括号配对、正文主体行数超限、跨文件重复代码块/表格、
冻结词表 `_Avoid_` 命中、中文夹多余空格。

用法:
    python audit_teardown.py "<教程目录>" [--json] [--no-readme-check]
                             [--glossary .work/glossary.md]
                             [--max-lines 600] [--max-lines-hard 900]

退出码: 有 error 时返回 1，否则 0。warn 不改变退出码。
只依赖标准库。
"""
import argparse
import hashlib
import json
import os
import re
import sys
import xml.etree.ElementTree as ET

SKIP_DIRS = {".work", ".git", "node_modules", ".obsidian"}

HEADING_RE = re.compile(r"^(#{1,6})\s+(.+?)\s*$")
HEADING_NUM_RE = re.compile(r"[0-9①-⑳⓪一二三四五六七八九十百千万两零]")
HEADING_LETTER_ENUM_RE = re.compile(r"(?:流程|版本|模块|阶段|方案|路线)\s*[A-Z]\b")
HEADING_COLON_RE = re.compile(r"[:：]")
HEADING_SUBTITLE_RE = re.compile(r"[·—（）()]")

CJK = "\u4e00-\u9fa5"
CJK_SPACE_RE = re.compile(r"[%s][ \t]+[%s]" % (CJK, CJK))

IMG_RE = re.compile(r"!\[([^\]]*)\]\(\s*<?([^)\s>]+)>?\s*(?:\"[^\"]*\"|\'[^\']*\')?\s*\)")
LINK_RE = re.compile(r"\[([^\]]+)\]\(\s*<?([^)\s>]+)>?\s*(?:\"[^\"]*\"|\'[^\']*\')?\s*\)")
HTML_IMG_RE = re.compile(r"<img\b[^>]*>", re.I)
HTML_SRC_RE = re.compile(r'\bsrc\s*=\s*["\']([^"\']+)["\']', re.I)
HTML_ALT_RE = re.compile(r'\balt\s*=\s*["\']([^"\']*)["\']', re.I)

BOX_CHARS = "├┌┐└┘┬┴┼┤┫┣━┃╔╗╚╝║═╠╣╦╩╬┏┓┗┛┳┻"
GENERIC_ALTS = {"图", "图1", "图一", "架构图", "示意图", "流程图", "配图", "image", "img", "pic"}
IMAGE_EXTS = {".svg", ".png", ".jpg", ".jpeg", ".webp", ".gif"}
SRC_LINE_REF_RE = re.compile(
    r"(?:[A-Za-z0-9_.\-/]+\.(?:py|ts|tsx|js|jsx|vue|yaml|yml|md|sh|json|toml|lock|txt):[0-9]+(?:-[0-9]+)?)"
)
WORK_REF_RE = re.compile(
    r"(?:\.work/|final-architecture\.md|baseline\.md|numbers\.md|codemap\.md|03-deepdive/)"
)
REVERSE_ENG_VOICE_RE = re.compile(
    r"(?:反向拆解|源码反推|源仓库|自带文档|自带\s*\d+\s*篇|冲突以代码为准|交叉校验|标「需验证」|旧口径)"
)
NAV_CHATTER_RE = re.compile(
    r"(?:请继续阅读|继续阅读\s*\[|上一篇|下一篇|前一篇|上一章|下一章|下一步进入|下个主题|下一主题"
    r"|本篇承接|承接\s*\[|前几章(?:已|已经)|章节衔接与阅读指引|延伸阅读(?:指引)?(?:\s*$|\s*[：:\[]))"
)
META_SIGNPOST_RE = re.compile(
    r"(?:本篇(?:是|聚焦|交代|拆解|梳理|回答|讲清|先把|按|系统|沉淀|记录|覆盖|围绕)"
    r"|本文(?:聚焦|交代|拆解|梳理|术语|数字口径|讲清|旨在)"
    r"|本章(?:聚焦|是|共|刻意|将原)"
    r"|进入.{0,12}(?:的第一站|这一章|收官篇章)"
    r"|作为.{0,16}(?:的开篇|的收官)"
    r"|读完(?:本篇|本文|本章)?(?:之后|后)?[，,]?\s*你(?:可以|能够|将)"
    r"|通读(?:并演练一遍)?(?:之后|后)[，,]?\s*你(?:可以|能够|将)"
    r"|完成.{1,20}(?:后|之后)[，,]?\s*(?:本篇|本文|本章|本主题)"
    r"|原独立主题《)"
)
CODE_PATH_WITH_EXT_RE = re.compile(
    r"(?<![A-Za-z0-9_.\-/])(?:[A-Za-z0-9_.\-]+/)+[A-Za-z0-9_.\-]+\."
    r"(?:py|ts|tsx|js|jsx|vue|go|rs|java|kt|cs|cpp|c|h|sql|toml|yaml|yml|json|ini|cfg|sh|ps1|css|scss|html)\b"
)
CODE_FILE_STANDALONE_RE = re.compile(
    r"(?<![A-Za-z0-9_.\-/])(?:"
    r"[A-Za-z0-9_\-]+\.(?:py|ts|tsx|jsx|vue|go|rs|java|kt|sql|toml|yaml|yml|ini|cfg|sh|ps1)"
    r"|(?:vite|eslint|tsconfig|tailwind|postcss|vitest|jest|babel|webpack)\.config\.[A-Za-z0-9]+"
    r"|tsconfig(?:\.[A-Za-z0-9_\-]+)?\.json"
    r"|package(?:-lock)?\.json|pyproject\.toml|alembic\.ini"
    r"|docker-compose(?:\.[A-Za-z0-9_\-]+)?\.ya?ml"
    r"|Dockerfile(?:\.[A-Za-z0-9_\-]+)?"
    r"|\.env(?:\.[A-Za-z0-9_\-]+)?"
    r")\b"
)
CODE_DIR_PATH_RE = re.compile(
    r"(?<![A-Za-z0-9_.\-/])(?:backend|frontend|frontend_admin|src|app|tests|scripts|migrations|alembic)"
    r"/(?:[A-Za-z0-9_.\-]+/)+[A-Za-z0-9_.\-]*"
)
SHELL_OR_TEXT_LANGS = {
    "", "bash", "sh", "shell", "zsh", "cmd", "bat",
    "powershell", "pwsh", "console", "text", "txt", "plain", "output", "log", "diff",
}


def norm_target(target):
    t = target.strip().replace("\\", "/")
    if t.startswith("<") and t.endswith(">"):
        t = t[1:-1]
    t = t.split("#", 1)[0].split("?", 1)[0]
    return t


def is_remote(t):
    return t.lower().startswith(("http://", "https://", "mailto:", "data:", "ftp://", "file://"))


class Audit:
    def __init__(self, root, glossary=None, max_lines=600, max_lines_hard=900,
                 profile="tutorial", svg_max_chars=450, svg_max_chars_hard=850):
        self.root = os.path.abspath(root)
        self.findings = []
        self.md_files = []
        self.asset_files = []
        self.asset_dirs = []
        self.refs_from_md = {}
        self.images_referenced = set()
        self.valid_svgs_by_md = {}
        self.max_lines = max_lines
        self.max_lines_hard = max_lines_hard
        self.svg_max_chars = svg_max_chars
        self.svg_max_chars_hard = svg_max_chars_hard
        self.profile = profile
        self.glossary_path = glossary
        self.avoid_terms = self.load_glossary(glossary)
        self.blocks = {}

    def add(self, level, code, path, line, message):
        self.findings.append({
            "level": level, "code": code,
            "file": os.path.relpath(path, self.root).replace("\\", "/") if path else "",
            "line": line, "message": message,
        })

    # ---------------------------------------------------------------- inventory
    def walk(self):
        for dirpath, dirnames, filenames in os.walk(self.root):
            dirnames[:] = [d for d in sorted(dirnames) if d not in SKIP_DIRS]
            if os.path.basename(dirpath) == "assets":
                self.asset_dirs.append(dirpath)
            for name in sorted(filenames):
                full = os.path.join(dirpath, name)
                low = name.lower()
                if low.endswith(".md"):
                    self.md_files.append(full)
                elif os.path.splitext(low)[1] in IMAGE_EXTS:
                    self.asset_files.append(full)

    # ------------------------------------------------------------------- helpers
    def chapter_key(self, md_path):
        rel = os.path.relpath(md_path, self.root).replace("\\", "/")
        parts = rel.split("/")[:-1]
        return "/".join(parts)

    def resolve(self, md_path, target):
        base = os.path.dirname(md_path)
        return os.path.normpath(os.path.join(base, target))

    # ------------------------------------------------------------ text-level checks
    def load_glossary(self, path):
        avoid = {}
        if not path or not os.path.exists(path):
            return avoid
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except OSError:
            return avoid
        current = None
        for raw in text.splitlines():
            line = raw.strip()
            m = re.match(r"^\*\*(.+?)\*\*\s*[:：]?\s*$", line)
            if m:
                current = m.group(1).strip()
                continue
            m = re.match(r"^_Avoid_\s*[:：]\s*(.+)$", line)
            if m and current:
                for word in re.split(r"[,，、]", m.group(1)):
                    w = word.strip().strip("`").strip()
                    if w and len(w) >= 2:
                        avoid[w] = current
        return avoid

    def prose_lines(self, lines):
        """返回代码围栏与 <details> 折叠块之外的正文行 [(行号, 文本)]。"""
        out, in_fence, in_details = [], False, False
        for i, ln in enumerate(lines, 1):
            s = ln.strip()
            if s.startswith("```") or s.startswith("~~~"):
                in_fence = not in_fence
                continue
            if in_fence:
                continue
            if s.lower().startswith("<details"):
                in_details = True
                continue
            if s.lower().startswith("</details"):
                in_details = False
                continue
            if not in_details:
                out.append((i, ln))
        return out

    def check_headings(self, path, prose):
        headings = []
        for i, ln in prose:
            m = HEADING_RE.match(ln)
            if m:
                headings.append((i, len(m.group(1)), m.group(2).strip()))
        if not headings:
            self.add("error", "no-heading", path, 0, "全文没有任何标题")
            return
        h1 = [h for h in headings if h[1] == 1]
        if not h1:
            self.add("error", "h1-missing", path, 0, "缺少 H1：每篇必须恰好一个 H1")
        elif len(h1) > 1:
            self.add("error", "h1-multiple", path, h1[1][0],
                     "出现 %d 个 H1（%s）：每篇只允许一个"
                     % (len(h1), "、".join(h[2] for h in h1)))

        prev = None
        for line_no, level, title in headings:
            if prev and level - prev[1] > 1:
                self.add("error", "heading-jump", path, line_no,
                         "标题层级跳跃：H%d「%s」之后直接是 H%d「%s」，应逐级下降"
                         % (prev[1], prev[2], level, title))
            prev = (line_no, level, title)

            if self.profile == "tutorial":
                if HEADING_NUM_RE.search(title) or HEADING_LETTER_ENUM_RE.search(title):
                    self.add("error", "heading-num", path, line_no,
                             "正文标题包含数字或编号「%s」：请移除数字与序号，将数量信息移入正文首句" % title)
                if HEADING_COLON_RE.search(title):
                    self.add("error", "heading-colon", path, line_no,
                             "正文标题包含冒号「%s」：补充说明应写入正文首句" % title)
                if HEADING_SUBTITLE_RE.search(title):
                    self.add("error", "heading-subtitle", path, line_no,
                             "正文标题包含副标题分隔符或括号「%s」：请精简为纯短语标题" % title)

        seen = {}
        for line_no, level, title in headings:
            key = (level, title)
            if key in seen:
                self.add("warn", "heading-dup", path, line_no,
                         "同名同级标题重复：「%s」（L%d 已出现过）" % (title, seen[key]))
            else:
                seen[key] = line_no

    def check_dup_lines(self, path, prose):
        prev_ln = ""
        prev_no = -1
        for i, ln in prose:
            s = ln.strip()
            if i == prev_no + 1 and len(s) > 15 and ln == prev_ln:
                self.add("warn", "dup-line", path, i,
                         "连续重复行（疑似复制粘贴残影）：%s" % s[:50])
            prev_ln = ln
            prev_no = i

    def check_brackets(self, path, prose):
        open_n = close_n = 0
        for _i, ln in prose:
            s = re.sub(r"^\s*(?:\*\*)?(?:\d+|[一二三四五六七八九十]+)\s*）", "", ln)
            s = re.sub(r"\*\*\s*(?:\d+|[一二三四五六七八九十]+)\s*）", "**", s)
            open_n += s.count("（")
            close_n += s.count("）")
        if open_n != close_n:
            self.add("error", "bracket-unbalanced", path, 0,
                     "正文全角括号不成对：「（」×%d，「）」×%d。批量替换最容易在这里出事"
                     % (open_n, close_n))

    def check_size(self, path, lines, prose_count):
        # 03-动手实现与验收.md 含大量真实源码块，文末 <details> 含驱动提示词原文；均按主体正文行数评估，避免误伤可落地源码
        is_impl_doc = os.path.basename(path) == "03-动手实现与验收.md"
        has_details = any("<details" in ln.lower() for ln in lines)
        n = prose_count if (is_impl_doc or has_details) else len(lines)
        if n > self.max_lines_hard:
            self.add("error", "file-too-long", path, 0,
                     "单篇主体 %d 行，超过硬上限 %d：必须拆文件或精简冗余"
                     % (n, self.max_lines_hard))
        elif n > self.max_lines:
            self.add("warn", "file-long", path, 0,
                     "单篇主体 %d 行，超过建议上限 %d：建议精简或拆分小节"
                     % (n, self.max_lines))

    def check_terms(self, path, prose):
        if not self.avoid_terms:
            return
        compiled = []
        for word, canonical in self.avoid_terms.items():
            if re.fullmatch(r"[A-Za-z][A-Za-z0-9 _\-]*", word):
                rx = re.compile(r"(?<![A-Za-z0-9_])%s(?![A-Za-z0-9_])"
                                % re.escape(word), re.I)
            else:
                rx = re.compile(re.escape(word))
            compiled.append((word, canonical, rx))
        for i, ln in prose:
            stripped = ln.strip()
            if stripped.startswith("    ") or stripped.startswith("_Avoid_"):
                continue
            scan = re.sub(r"`[^`]*`", "", ln)
            for word, canonical, rx in compiled:
                if rx.search(scan):
                    self.add("error", "avoid-term", path, i,
                             "用了冻结词表的避用词「%s」，应写作「%s」" % (word, canonical))
                    break

    def check_cjk_space(self, path, prose):
        hits, first = 0, 0
        skip_before = set("步章节条款项式页档阶段")
        for i, ln in prose:
            scan = re.sub(r"`[^`]*`", "X", ln)
            for m in CJK_SPACE_RE.finditer(scan):
                if m.group(0)[0] in skip_before:
                    continue
                if hits == 0:
                    first = i
                hits += 1
        if hits:
            self.add("warn", "cjk-space", path, first,
                     "中文之间出现多余空格（共 %d 处）：机械替换的典型伤口" % hits)

    def collect_blocks(self, path, lines):
        rel = os.path.relpath(path, self.root).replace("\\", "/")
        i = 0
        in_details = False
        while i < len(lines):
            s = lines[i].strip().lower()
            if s.startswith("<details"):
                in_details = True
            elif s.startswith("</details"):
                in_details = False
            if not in_details and lines[i].strip().startswith("```"):
                start = i + 1
                j = start
                while j < len(lines) and not lines[j].strip().startswith("```"):
                    j += 1
                body = "\n".join(lines[start:j])
                if body.count("\n") >= 2 and len(body.strip()) >= 80:
                    self.register_block("code", body, rel, i + 1)
                i = j + 1
                continue
            i += 1
        i = 0
        in_details = False
        while i < len(lines):
            s = lines[i].strip().lower()
            if s.startswith("<details"):
                in_details = True
            elif s.startswith("</details"):
                in_details = False
            if not in_details and lines[i].lstrip().startswith("|") and i + 1 < len(lines) \
                    and re.match(r"^\s*\|[\s:\-|]+\|\s*$", lines[i + 1]):
                start = i
                j = i
                while j < len(lines) and lines[j].lstrip().startswith("|"):
                    j += 1
                if j - start >= 3:
                    self.register_block("table", "\n".join(lines[start:j]), rel, start + 1)
                i = j
                continue
            i += 1

    def register_block(self, kind, body, rel, line):
        normalized = re.sub(r"\s+", " ", body).strip()
        fp = hashlib.sha1(("%s|%s" % (kind, normalized)).encode("utf-8")).hexdigest()
        self.blocks.setdefault((kind, fp), []).append((rel, line))

    def report_duplicates(self):
        for (kind, _fp), places in self.blocks.items():
            if len(places) < 2 or len({p[0] for p in places}) < 2:
                continue
            head = places[0]
            others = "、".join("%s:%d" % (p[0], p[1]) for p in places[1:])
            self.add("warn", "duplicate-block", os.path.join(self.root, head[0]), head[1],
                     "%s重复出现在多个文件（另有 %s）：按 ownership.md 只留一个 owner"
                     % ("代码块" if kind == "code" else "表格", others))

    # --------------------------------------------------------------------- checks
    def check_md(self, path):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except UnicodeDecodeError:
            self.add("error", "encoding", path, 0, "文件不是 UTF-8，中文文档请统一用 UTF-8 保存")
            return
        rel = os.path.relpath(path, self.root).replace("\\", "/")
        lines = text.splitlines()
        self.refs_from_md[path] = rel
        chapter = self.chapter_key(path)

        for m in IMG_RE.finditer(text):
            alt, target = m.group(1).strip(), norm_target(m.group(2))
            line_no = text[:m.start()].count("\n") + 1
            if target:
                self.images_referenced.add(os.path.normpath(os.path.join(os.path.dirname(path), target)))
            if self.profile != "skill":
                self.check_image_ref(path, line_no, alt, target, chapter)

        for m in HTML_IMG_RE.finditer(text):
            raw = m.group(0)
            line_no = text[:m.start()].count("\n") + 1
            src_m = HTML_SRC_RE.search(raw)
            alt_m = HTML_ALT_RE.search(raw)
            alt = (alt_m.group(1) if alt_m else "").strip()
            if src_m and self.profile != "skill":
                self.check_image_ref(path, line_no, alt, norm_target(src_m.group(1)), chapter)

        def mask_image(m):
            return "!" + "".join("\n" if ch == "\n" else " " for ch in m.group(0)[1:])

        for m in LINK_RE.finditer(IMG_RE.sub(mask_image, text)):
            label, target = m.group(1).strip(), norm_target(m.group(2))
            if not target or is_remote(target):
                continue
            line_no = text[:m.start()].count("\n") + 1
            if "/" not in target and target == os.path.basename(path):
                self.add("error", "self-link", path, line_no,
                         "链接指向本篇自己（%s）" % target)
                continue
            full = self.resolve(path, target)
            if not os.path.exists(full):
                self.add("error", "broken-link", path, line_no,
                         "链接目标不存在: %s" % target)

        for i, ln in enumerate(lines, 1):
            if ln.strip().lower().startswith("```mermaid") or ln.strip().lower() == "``` mermaid":
                self.add("error", "mermaid", path, i, "出现了 Mermaid 代码块：本工坊禁用 Mermaid，图只能手写 SVG 文件")

        if self.profile != "skill":
            for i, ln in enumerate(lines, 1):
                if "<svg" in ln.lower():
                    self.add("error", "svg-inline", path, i,
                             "正文里出现了 SVG 源码：图必须是 .svg 文件 + 相对路径引用")

        for i, ln in enumerate(lines, 1):
            if re.match(r"^\s*\|[\s:\-|]+\|\s*$", ln):
                continue
            if any(ch in ln for ch in BOX_CHARS) or "-->" in ln or "===>" in ln or ln.count("|--") > 0:
                self.add("warn", "charart", path, i,
                         "疑似字符画/目录树：仅纯文件目录清单可接受；若在表达模块关系或流程，必须换成 SVG")
                break

        if ".png" in text.lower() or ".jpg" in text.lower() or ".webp" in text.lower():
            if "示意图" not in text:
                self.add("warn", "ai-label", path, 0,
                         "本篇引用了 PNG/JPG 配图，但全文未见「示意图」标注；若含 AI 生图须显式标注")

        prose = self.prose_lines(lines)
        self.check_headings(path, prose)
        self.check_dup_lines(path, prose)
        self.check_brackets(path, prose)
        self.check_size(path, lines, len(prose))
        self.check_terms(path, prose)
        self.check_cjk_space(path, prose)
        if self.profile == "tutorial":
            self.check_source_leaks(path, prose)
            self.check_code_path_isolation(path, rel, prose)
            self.check_impl_code_substance(path, rel, lines)
        self.collect_blocks(path, lines)

    def check_code_path_isolation(self, path, rel, prose):
        """01-功能全景与实战 01/02 严禁出现真实代码文件路径或代码文件名指引。"""
        is_restricted = (
            re.match(r"^01-功能全景/[^/]+\.md$", rel)
            or re.match(r"^04-渐进式实战/[^/]+/(?:01-设计认知与流转|02-亮点与难点)\.md$", rel)
        )
        if not is_restricted:
            return
        for i, ln in prose:
            # 去掉 URL、图片链接与站内 Markdown 链接目标，只审正文可见词与行内代码
            scan = re.sub(r"https?://[^\s\)\]>]+", "", ln)
            scan = IMG_RE.sub("", scan)
            scan = LINK_RE.sub(r"\1", scan)
            hit = (
                CODE_PATH_WITH_EXT_RE.search(scan)
                or CODE_FILE_STANDALONE_RE.search(scan)
                or CODE_DIR_PATH_RE.search(scan)
            )
            if hit:
                self.add("error", "code-path-leak", path, i,
                         "本篇禁止出现真实代码文件路径指引「%s」：请改用中文模块与职责概念表达（真实路径仅留 02-代码架构 与 03-动手实现与验收）"
                         % hit.group(0))

    def check_impl_code_substance(self, path, rel, lines):
        """04-渐进式实战/*/03-动手实现与验收.md 必须包含真实可落地业务/配置源码，严禁退化为纯命令行验收单。"""
        if not re.match(r"^04-渐进式实战/[^/]+/03-动手实现与验收\.md$", rel):
            return
        in_fence, in_details = False, False
        cur_lang, cur_nonempty = "", 0
        src_blocks, src_lines = 0, 0
        for ln in lines:
            s = ln.strip()
            low = s.lower()
            if not in_fence:
                if low.startswith("<details"):
                    in_details = True
                    continue
                if low.startswith("</details"):
                    in_details = False
                    continue
            if in_details:
                continue
            if s.startswith("```") or s.startswith("~~~"):
                if not in_fence:
                    in_fence = True
                    cur_lang = s[3:].strip().split()[0].lower() if s[3:].strip() else ""
                    cur_nonempty = 0
                else:
                    in_fence = False
                    if cur_lang not in SHELL_OR_TEXT_LANGS and cur_nonempty >= 3:
                        src_blocks += 1
                        src_lines += cur_nonempty
                continue
            if in_fence and s:
                cur_nonempty += 1
        if src_blocks == 0:
            self.add("error", "step-impl-no-code", path, 0,
                     "动手实现篇缺少真实业务或配置源码代码块（当前仅有命令行或纯文本块）：严禁退化为纯 curl/pytest 验收清单")
        elif src_lines < 40:
            self.add("warn", "step-impl-thin", path, 0,
                     "动手实现篇真实源码累计仅 %d 行（建议 >= 40 行）：请核查是否遗漏关键可落地源码" % src_lines)

    def check_source_leaks(self, path, prose):
        for i, ln in prose:
            scan = re.sub(r"https?://[^\s\)]+", "", ln)
            m = SRC_LINE_REF_RE.search(scan)
            if m:
                self.add("error", "source-line-leak", path, i,
                         "正文出现源码行号引用「%s」：溯源只留 .work/ 底稿，教程正文严禁暴露行号" % m.group(0))
            wm = WORK_REF_RE.search(ln)
            if wm and os.path.basename(path) != "README.md":
                self.add("error", "work-ref-leak", path, i,
                         "正文引用内部过程文件「%s」：不要把写作流水线底稿暴露给读者" % wm.group(0))
            rm = REVERSE_ENG_VOICE_RE.search(ln)
            if rm:
                self.add("error", "reverse-eng-voice", path, i,
                         "正文出现反向拆解上帝视角措辞「%s」：请改为「项目尚未实现、从零设计搭建」的构建视角" % rm.group(0))
            if os.path.basename(path) != "README.md":
                nm = NAV_CHATTER_RE.search(ln)
                if nm:
                    self.add("error", "nav-chatter", path, i,
                             "正文出现上下篇串场、文末过渡或延伸阅读导航话术「%s」：开篇直入主题摘要，文末直接收在最后一条结论（不改成延伸阅读）" % nm.group(0))
                mm = META_SIGNPOST_RE.search(ln)
                if mm:
                    self.add("error", "meta-signpost", path, i,
                             "正文出现教程报幕腔或自我介绍元叙述「%s」：请删掉位置介绍与读后感承诺，直接陈述现状痛点、核心问题与方案边界" % mm.group(0))

    def check_image_ref(self, path, line_no, alt, target, chapter):
        if not target:
            self.add("error", "image-empty", path, line_no, "图片引用没有路径")
            return
        if is_remote(target):
            return
        if not alt:
            self.add("error", "alt-missing", path, line_no,
                     "图片缺少 alt：%s（alt 要写清这张图说明了什么）" % target)
        else:
            clean_alt = re.sub(r"\|\s*\d+(?:x\d+)?\s*$", "", alt).strip()
            if len(clean_alt) < 4 or clean_alt.lower() in GENERIC_ALTS:
                self.add("warn", "alt-generic", path, line_no,
                         "alt 过于笼统（%r）：请写清这张图表达的结构或流转" % alt)

        full = self.resolve(path, target)
        if not os.path.exists(full):
            self.add("error", "image-missing", path, line_no,
                     "配图文件不存在: %s" % target)
            return
        if full.lower().endswith(".svg"):
            self.valid_svgs_by_md.setdefault(path, []).append(full)
        rel_img = os.path.relpath(full, self.root).replace("\\", "/")
        chapter_prefix = (chapter + "/assets/") if chapter else "assets/"
        in_own_assets = rel_img.startswith(chapter_prefix)
        in_global_assets = rel_img.startswith("assets/")
        if not (in_own_assets or in_global_assets):
            self.add("error", "image-location", path, line_no,
                     "配图不在同级 assets/ 下: %s（推荐就近存放在 %s）" % (rel_img, chapter_prefix))
        elif not in_own_assets and chapter:
            self.add("warn", "image-wrong-chapter", path, line_no,
                     "配图未就近放在本章同级 assets/ 下: %s（建议移至 %s）" % (rel_img, chapter_prefix))

    def check_svg(self, path):
        try:
            with open(path, encoding="utf-8") as fh:
                text = fh.read()
        except UnicodeDecodeError:
            self.add("error", "svg-encoding", path, 0, "SVG 不是 UTF-8")
            return
        low = text.lower()
        if "<svg" not in low:
            self.add("error", "svg-root", path, 0, "缺少 <svg> 根标签")
        if "xmlns" not in low:
            self.add("error", "svg-xmlns", path, 0, "缺少 xmlns 命名空间，浏览器可能不渲染")
        if "viewbox" not in low:
            self.add("error", "svg-viewbox", path, 0, "缺少 viewBox：宽度自适应靠它，不要写死 width/height 像素")
        if re.search(r'<svg[^>]*\bwidth\s*=\s*["\']?\d', low):
            self.add("warn", "svg-fixed-width", path, 0, "SVG 写死了 width 像素值：改用 viewBox 自适应")
        if len(text.strip()) < 40:
            self.add("error", "svg-empty", path, 0, "SVG 内容近乎为空")
            return
        try:
            ET.fromstring(text)
        except ET.ParseError as exc:
            self.add("error", "svg-xml", path, 0, "SVG XML 语法错误: %s" % exc)
            return

        if "vertical-rl" in low or "vertical-lr" in low:
            self.add("error", "svg-vertical-text", path, 0,
                     "SVG 包含竖排文字（writing-mode vertical）：请改为横排标签")

        font_sizes = [float(m.group(1)) for m in re.finditer(r'font-size\s*=\s*["\'](\d+(?:\.\d+)?)', low)]
        if font_sizes and min(font_sizes) < 10.0:
            self.add("warn", "svg-tiny-font", path, 0,
                     "SVG 最小字号仅 %.1fpx（建议 >= 10.5px，避免塞满小字段落）" % min(font_sizes))

        text_nodes = re.findall(r"<text[^>]*>(.*?)</text>", text, re.S | re.I)
        plain_texts = [re.sub(r"<[^>]+>", "", t).strip() for t in text_nodes]
        if self.profile == "tutorial":
            for pt in plain_texts:
                sm = SRC_LINE_REF_RE.search(pt)
                if sm:
                    self.add("error", "svg-source-line-leak", path, 0,
                             "SVG 图内出现源码行号「%s」：图内只留模块名与关键参数锚点" % sm.group(0))
                    break
        total_chars = sum(len(pt) for pt in plain_texts)
        if total_chars > self.svg_max_chars_hard:
            self.add("error", "svg-text-bloat", path, 0,
                     "SVG 图内文字高达 %d 字（硬上限 %d）：已退化为套框文字表，请将正文批注移回文档"
                     % (total_chars, self.svg_max_chars_hard))
        elif total_chars > self.svg_max_chars:
            self.add("warn", "svg-text-heavy", path, 0,
                     "SVG 图内文字偏多（%d 字，建议 <= %d）：检查是否夹带多余解释句"
                     % (total_chars, self.svg_max_chars))

    def check_assets(self):
        if not self.asset_files and not self.asset_dirs:
            return
        for path in self.asset_files:
            if path.lower().endswith(".svg"):
                self.check_svg(path)
            ref = os.path.normpath(path)
            if ref not in self.images_referenced:
                self.add("warn", "asset-orphan", path, 0,
                         "配图没有被任何正文引用（孤立文件）：要么补引用，要么清理")
        for d in self.asset_dirs:
            entries = [e for e in os.listdir(d) if not e.startswith(".")]
            if not entries:
                self.add("warn", "asset-dir-empty", d, 0,
                         "空的配图目录：建了却一张图都没有")

    def check_required_svgs(self):
        """01-功能全景 / 02-代码架构 / 04-渐进式实战/*/01-设计认知与流转 每篇必配至少 1 张有效 SVG。"""
        if self.profile != "tutorial":
            return
        for md in self.md_files:
            rel = os.path.relpath(md, self.root).replace("\\", "/")
            has_svg = bool(self.valid_svgs_by_md.get(md))
            if has_svg:
                continue
            if re.match(r"^01-功能全景/[^/]+\.md$", rel):
                self.add("error", "overview-svg-missing", md, 0,
                         "功能全景篇缺少 SVG 配图：01-功能全景/ 下每一篇至少需要 1 张手写 SVG 图（推荐全景图 + 分步流程图）")
            elif re.match(r"^02-代码架构/[^/]+\.md$", rel):
                self.add("error", "arch-svg-missing", md, 0,
                         "代码架构篇缺少 SVG 配图：02-代码架构/ 下每一篇（含总览与单模块篇）至少需要 1 张手写 SVG 图")
            elif re.match(r"^04-渐进式实战/[^/]+/01-设计认知与流转\.md$", rel):
                self.add("error", "step-design-svg-missing", md, 0,
                         "设计认知与流转篇缺少 SVG 配图：每个实战主题的 01-设计认知与流转.md 至少需要 1 张手写 SVG 图")

    def check_step_bundle(self):
        """04-渐进式实战 目录形态（禁散落 .md）与三篇制完整性检查（仅 tutorial）。"""
        if self.profile != "tutorial":
            return
        new_bundle = {"01-设计认知与流转.md", "02-亮点与难点.md", "03-动手实现与验收.md"}
        legacy_bundle = {"00-来龙去脉.md", "01-亮点难点.md", "02-功能流程与架构.md", "03-具体实现.md"}
        by_dir = {}
        for md in self.md_files:
            rel = os.path.relpath(md, self.root).replace("\\", "/")
            if re.match(r"^04-渐进式实战/[^/]+\.md$", rel):
                self.add("error", "practical-loose-md", md, 0,
                         "04-渐进式实战/ 根目录禁止散落 Markdown 文件：只放编号主题子目录，总导航统一归根目录 README.md")
            by_dir.setdefault(os.path.dirname(md), set()).add(os.path.basename(md))
        for d, names in sorted(by_dir.items()):
            rel_d = os.path.relpath(d, self.root).replace("\\", "/")
            in_practical_sub = bool(re.match(r"^04-渐进式实战/[^/]+$", rel_d))
            if (names & new_bundle) or in_practical_sub:
                missing = sorted(new_bundle - names)
                if missing:
                    self.add("error", "step-bundle-incomplete", d, 0,
                             "实战主题三篇制缺件（缺少 %s）" % "、".join(missing))
            elif names & legacy_bundle:
                self.add("warn", "step-legacy-bundle", d, 0,
                         "检测到旧版四件套文件名：新版规范推荐合并为三篇制（01-设计认知与流转 / 02-亮点与难点 / 03-动手实现与验收）")

    def check_readme(self, strict=False):
        readme = os.path.join(self.root, "README.md")
        if not os.path.exists(readme):
            self.add("error", "readme-missing", readme, 0,
                     "缺少 README.md 总索引（Phase 6 必产出：导航表要链到每一个文件）")
            return
        text = open(readme, encoding="utf-8", errors="replace").read()
        missing, folder_level = [], []
        for md in self.md_files:
            if os.path.abspath(md) == os.path.abspath(readme):
                continue
            rel = os.path.relpath(md, self.root).replace("\\", "/")
            if rel in text:
                continue
            folder = os.path.dirname(rel)
            if folder and (folder + "/") in text:
                folder_level.append(rel)
            else:
                missing.append(rel)
        if missing:
            self.add("error", "readme-coverage", readme, 0,
                     "README 导航既没链到这些文件、也没链到它们所在目录: " + "、".join(missing))
        if folder_level and strict:
            self.add("error", "readme-folder-level", readme, 0,
                     "README 只链到目录、没有链到这些文件（strict 模式不允许）: " + "、".join(folder_level))
        elif folder_level:
            self.add("warn", "readme-folder-level", readme, 0,
                     "README 只链到目录（%d 个文件靠目录链接间接可达）" % len(folder_level))

    # ---------------------------------------------------------------------- run
    def run(self, readme_check=True, readme_strict=False):
        if not os.path.isdir(self.root):
            raise SystemExit("目录不存在: %s" % self.root)
        if self.glossary_path and not os.path.exists(self.glossary_path):
            self.add("warn", "glossary-missing", self.root, 0,
                     "指定了词表但文件不存在：%s（术语检查已跳过）" % self.glossary_path)
        self.walk()
        if not self.md_files:
            raise SystemExit("目录里没有 Markdown 文件: %s" % self.root)
        for md in self.md_files:
            self.check_md(md)
        self.report_duplicates()
        self.check_assets()
        self.check_required_svgs()
        self.check_step_bundle()

        if readme_check:
            self.check_readme(strict=readme_strict)
        return self.findings


def main():
    parser = argparse.ArgumentParser(description="拆解教程交付物机械审计")
    parser.add_argument("root", help="教程目录，如 ./项目名-拆解教程")
    parser.add_argument("--json", action="store_true", help="输出 JSON")
    parser.add_argument("--no-readme-check", action="store_true", help="跳过 README 导航覆盖检查")
    parser.add_argument("--glossary", default=None,
                        help="术语表路径（.work/glossary.md），给了才做术语避用词检查")
    parser.add_argument("--max-lines", type=int, default=600, help="单篇主体行数建议上限，默认 600")
    parser.add_argument("--max-lines-hard", type=int, default=900, help="单篇主体行数硬上限，默认 900")
    parser.add_argument("--svg-max-chars", type=int, default=450, help="单张 SVG 建议最大字数，默认 450")
    parser.add_argument("--svg-max-chars-hard", type=int, default=850, help="单张 SVG 硬上限字数，默认 850")
    parser.add_argument("--readme-strict", action="store_true",
                        help="README 必须直接链到每一个文件")
    parser.add_argument("--profile", choices=["tutorial", "skill"], default="tutorial",
                        help="tutorial（默认）＝检查教程交付物；skill＝检查 skill 说明仓库")
    args = parser.parse_args()

    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass

    findings = Audit(
        args.root,
        glossary=args.glossary,
        profile=args.profile,
        max_lines=args.max_lines,
        max_lines_hard=args.max_lines_hard,
        svg_max_chars=args.svg_max_chars,
        svg_max_chars_hard=args.svg_max_chars_hard,
    ).run(readme_check=not args.no_readme_check, readme_strict=args.readme_strict)
    errors = [f for f in findings if f["level"] == "error"]
    warns = [f for f in findings if f["level"] == "warn"]

    if args.json:
        print(json.dumps({"root": args.root, "errors": errors, "warnings": warns,
                          "error_count": len(errors), "warning_count": len(warns)},
                         ensure_ascii=False, indent=2))
        return 1 if errors else 0

    def show(title, items):
        print("\n== %s (%d) ==" % (title, len(items)))
        for f in items:
            loc = "%s:%d" % (f["file"], f["line"]) if f["line"] else (f["file"] or "-")
            print(" [%s] %-22s %s" % (f["code"], loc, f["message"]))
        if not items:
            print(" 无")

    show("ERROR", errors)
    show("WARN", warns)
    print("\n结论: %d error, %d warn  →  %s" % (
        len(errors), len(warns), "未通过，先修 error" if errors else "机械检查通过（warn 需人眼确认）"))
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
