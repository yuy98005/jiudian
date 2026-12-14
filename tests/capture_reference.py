# -*- coding: utf-8 -*-
"""解析测试所需的本地抓包参考资产。

源码和断言必须来自当前 worktree；capture-evidence 与 daxin-agent/capture 被
.gitignore 排除，分离 worktree 不会复制它们。为避免回退到主仓源码，只有这些
只读参考资产在本地缺失时，才从当前 worktree 所属主仓的同名目录读取。
"""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _main_repo_root():
    dot_git = ROOT / '.git'
    if dot_git.is_dir():
        return ROOT
    if dot_git.is_file():
        text = dot_git.read_text(encoding='utf-8').strip()
        if text.startswith('gitdir:'):
            gitdir = Path(text.split(':', 1)[1].strip()).resolve()
            # <repo>/.git/worktrees/<name> -> <repo>
            if gitdir.parent.name == 'worktrees' and gitdir.parent.parent.name == '.git':
                return gitdir.parent.parent.parent
    return ROOT


MAIN_ROOT = _main_repo_root()
LOCAL_EVIDENCE = ROOT / 'capture-evidence'
MAIN_EVIDENCE = MAIN_ROOT / 'capture-evidence'
LOCAL_AGENT_CAPTURE = ROOT / 'daxin-agent' / 'capture'
MAIN_AGENT_CAPTURE = MAIN_ROOT / 'daxin-agent' / 'capture'


def evidence_path(*parts):
    rel = Path(*parts)
    local = LOCAL_EVIDENCE / rel
    if local.exists():
        return local
    return MAIN_EVIDENCE / rel


def reference_path(*parts):
    rel = Path(*parts)
    local = ROOT / rel
    if local.exists():
        return local
    return MAIN_ROOT / rel
