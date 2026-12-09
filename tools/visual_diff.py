#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""盘点真实/本地截图，生成代表页视觉差异结果与视觉基线补拍计划。"""
import argparse
import hashlib
import json
import re
import struct
import sys
from collections import Counter
from pathlib import Path

try:
    from PIL import Image, ImageChops
    import PIL
    PIL_AVAILABLE = True
    PIL_VERSION = PIL.__version__
except Exception:
    Image = None
    ImageChops = None
    PIL_AVAILABLE = False
    PIL_VERSION = None

ROOT = Path('/opt/workspaces/other-project')
IMAGE_EXTS = {'.png', '.jpg', '.jpeg', '.webp'}
GAME_IDS = {'2001', '2002', '2003', '2102', '2103', '2202', '2203', '2300', '2301'}
SIMILAR_MAX_RATIO = 0.005
SIMILAR_MAX_MEAN_DIFF = 1.0
DEFAULT_MEMBER_ROUTES = {
    '2001': ('liangm', '两面盘'),
    '2002': ('liangm', '两面盘'),
    '2003': ('liangm', '两面盘'),
    '2102': ('zhengh', '整合'),
    '2103': ('zhengh', '整合'),
    '2202': ('liangm', '两面盘'),
    '2203': ('liangm', '两面盘'),
    '2300': ('zhengh', '整合'),
    '2301': ('zhengh', '整合'),
}

TARGETS = [
    {
        'id': 'member-2001-liangm',
        'priority': 'P0',
        'end': 'member',
        'game_id': '2001',
        'page_key': 'liangm',
        'title': '会员 2001 两面盘',
        'real_candidates': ['capture-evidence/member-pc/shots/pc-open.png'],
        'local_candidates': [
            'capture-evidence/local-verification/member/2001/liangm.png',
            'capture-evidence/local-verification/page-audit/member/2001/liangm/page.png',
        ],
        'real_note': 'pc-open 是真实会员首页默认 2001 两面盘；pc-game2001-open 带测速弹窗，不作为干净基线。',
        'local_note': '优先使用人工补拍的页面级截图；page-audit 截图作为兜底。',
        'review_note': '初判布局骨架接近；差异集中在期号、开奖号码、账户余额、最新注单和两面长龙等动态数据。',
    },
    {
        'id': 'member-2001-guany',
        'priority': 'P0',
        'end': 'member',
        'game_id': '2001',
        'page_key': 'guany',
        'title': '会员 2001 冠亚军组合',
        'real_candidates': [],
        'local_candidates': [
            'capture-evidence/local-verification/member/2001/guany.png',
            'capture-evidence/local-verification/page-audit/member/2001/guany/page.png',
        ],
        'real_note': '现有真实截图只有游戏打开/导航级画面，没有确认停留在 guany hash 的页面级截图。',
        'local_note': '本地已有页面级截图，但不能伪造真实对比。',
    },
    {
        'id': 'member-2001-waybet',
        'priority': 'P0',
        'end': 'member',
        'game_id': '2001',
        'page_key': 'waybet.waybet',
        'title': '会员 2001 方式投',
        'real_candidates': [],
        'local_candidates': [
            'capture-evidence/local-verification/member/2001/waybet.waybet.png',
            'capture-evidence/local-verification/page-audit/member/2001/waybet.waybet/page.png',
        ],
        'real_note': '现有真实截图没有确认停留在 waybet.waybet hash 的页面级画面。',
        'local_note': '本地已有页面级截图，等待真实基线。',
    },
    {
        'id': 'agent-2001-monitor',
        'priority': 'P0',
        'end': 'agent',
        'game_id': '2001',
        'page_key': 'monitor.monitor',
        'title': '代理 2001 即时注单-冠亚和',
        'real_candidates': [],
        'local_candidates': [
            'capture-evidence/local-verification/agent/2001/monitor.monitor.png',
            'capture-evidence/local-verification/page-audit/agent/2001/monitor.monitor/page.png',
        ],
        'real_note': '真实 agent-game2001-open 是游戏打开后的默认跟投/公告类画面，不是 monitor.monitor。',
        'local_note': '本地已有即时注单页面级截图，等待真实同 hash 基线。',
    },
    {
        'id': 'agent-2001-account-list',
        'priority': 'P0',
        'end': 'agent',
        'game_id': '2001',
        'page_key': 'account.list',
        'title': '代理 2001 账户列表',
        'real_candidates': [],
        'local_candidates': [
            'capture-evidence/local-verification/agent/2001/account.list.png',
            'capture-evidence/local-verification/page-audit/agent/2001/account.list/page.png',
        ],
        'real_note': '现有真实代理截图没有确认停留在 account.list hash 的页面级画面。',
        'local_note': '本地已有账户列表页面级截图，等待真实同 hash 基线。',
    },
    {
        'id': 'member-2102-zhengh',
        'priority': 'P1',
        'end': 'member',
        'game_id': '2102',
        'page_key': 'zhengh',
        'title': '会员 2102 时时彩整合',
        'real_candidates': ['capture-evidence/member-pc/shots/pc-game2102-open.png'],
        'local_candidates': ['capture-evidence/local-verification/page-audit/member/2102/zhengh/page.png'],
        'real_note': '真实 2102 游戏打开默认停在整合页；截图中同时有测速/参数错误弹窗，属于当时真实状态。',
        'local_note': '本地 page-audit 同 hash 截图。',
        'review_note': '真实图含测速弹窗而本地没有；两边均有参数错误弹窗。底层整合布局可粗略对比，精细验收需补拍无测速弹窗版本。',
    },
    {
        'id': 'member-2202-liangm',
        'priority': 'P1',
        'end': 'member',
        'game_id': '2202',
        'page_key': 'liangm',
        'title': '会员 2202 快乐彩两面盘',
        'real_candidates': ['capture-evidence/member-pc/shots/pc-game2202-open.png'],
        'local_candidates': ['capture-evidence/local-verification/page-audit/member/2202/liangm/page.png'],
        'real_note': '真实 2202 游戏打开默认停在两面盘。',
        'local_note': '本地 page-audit 同 hash 截图。',
        'review_note': '真实图处于封盘灰态，本地为开盘彩态；当前高差异主要由状态差异主导，不能直接解释为布局错误。',
    },
    {
        'id': 'member-2300-zhengh',
        'priority': 'P1',
        'end': 'member',
        'game_id': '2300',
        'page_key': 'zhengh',
        'title': '会员 2300 快三整合',
        'real_candidates': ['capture-evidence/member-pc/shots/pc-game2300-open.png'],
        'local_candidates': ['capture-evidence/local-verification/page-audit/member/2300/zhengh/page.png'],
        'real_note': '真实 2300 游戏打开默认停在整合页，截图中有参数错误弹窗。',
        'local_note': '本地 page-audit 同 hash 截图。',
        'review_note': '两边均有参数错误弹窗；快三整合骨架、右侧开奖结果和赔率区可比，差异主要来自期号、注单和开奖历史动态数据。',
    },
    {
        'id': 'member-2300-yuxx',
        'priority': 'P1',
        'end': 'member',
        'game_id': '2300',
        'page_key': 'yuxx',
        'title': '会员 2300 鱼虾蟹骰宝',
        'real_candidates': [],
        'local_candidates': ['capture-evidence/local-verification/page-audit/member/2300/yuxx/page.png'],
        'real_note': '现有真实 2300 截图停留在整合页，没有鱼虾蟹骰宝子标签画面。',
        'local_note': '本地已有鱼虾蟹骰宝页面级截图，等待真实子标签基线。',
    },
]


def sha256_file(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def png_size(path):
    try:
        with path.open('rb') as f:
            head = f.read(24)
        if len(head) >= 24 and head[:8] == b'\x89PNG\r\n\x1a\n' and head[12:16] == b'IHDR':
            return struct.unpack('>II', head[16:24])
    except Exception:
        pass
    return (None, None)


def infer_end(rel, source_capture):
    parts = rel.parts
    if len(parts) > 1 and parts[0] == 'local-verification' and parts[1] in ('member', 'agent'):
        return parts[1]
    if len(parts) > 2 and parts[0] == 'local-verification' and parts[1] == 'page-audit':
        return parts[2]
    for token in (source_capture, rel.as_posix()):
        if token.startswith('agent') or '/agent' in token or 'agent-' in token:
            return 'agent'
        if token.startswith('member') or '/member' in token or 'member-' in token:
            return 'member'
    return None


def infer_image_meta(path, root):
    rel = path.relative_to(root / 'capture-evidence')
    parts = rel.parts
    stem = path.stem
    scope = 'local' if parts[0] == 'local-verification' else 'real'
    source_capture = parts[0] if scope == 'real' else '/'.join(parts[:2])
    kind = 'other'
    route_key = None
    game_id = None
    end = infer_end(rel, source_capture)

    if scope == 'local':
        if len(parts) >= 6 and parts[1] == 'page-audit':
            kind = 'local_page_audit_route'
            end = parts[2]
            game_id = parts[3]
            route_key = parts[4]
        elif len(parts) >= 4 and parts[1] in ('member', 'agent'):
            kind = 'local_curated_route'
            end = parts[1]
            game_id = parts[2]
            route_key = stem
        elif len(parts) >= 4 and parts[1] == 'game-switch':
            kind = 'local_game_switch'
            end = parts[2]
            game_id = stem if stem in GAME_IDS else None
        elif len(parts) >= 3 and parts[1] == 'entry':
            kind = 'local_entry'
            end = parts[2]
        elif 'context' in parts[1]:
            kind = 'local_context_probe'
    else:
        m = re.search(r'(?:pc|agent|h5)-game(\d{4})-open$', stem)
        if m:
            kind = 'real_game_open'
            game_id = m.group(1)
        elif stem in ('pc-open', 'agent-open', 'h5-open'):
            kind = 'real_shell_open'
        elif 'nav' in stem:
            kind = 'real_shell_nav'
        elif 'login' in stem:
            kind = 'real_login_probe'
        elif stem.startswith('h5-game'):
            kind = 'real_game_open'
        elif re.match(r'agent-game\d{4}-.+$', stem):
            kind = 'real_named_route_unconfirmed'
            route_key = re.sub(r'^agent-game\d{4}-', '', stem)

    if not game_id:
        for token in re.findall(r'(?<!\d)(20\d{2}|21\d{2}|22\d{2}|23\d{2})(?!\d)', rel.as_posix()):
            if token in GAME_IDS:
                game_id = token
                break

    info = {
        'path': rel.as_posix(),
        'scope': scope,
        'source_capture': source_capture,
        'kind': kind,
        'end': end,
        'game_id': game_id,
        'route_key': route_key,
        'bytes': path.stat().st_size,
        'sha256': sha256_file(path),
        'width': None,
        'height': None,
    }
    if PIL_AVAILABLE:
        try:
            with Image.open(path) as im:
                info['width'], info['height'] = im.size
                info['mode'] = im.mode
        except Exception as exc:
            info['read_error'] = str(exc)
    else:
        info['width'], info['height'] = png_size(path)
        info['mode'] = None
    return info


def scan_images(root):
    rows = []
    evidence = root / 'capture-evidence'
    for path in sorted(evidence.rglob('*')):
        if not path.is_file() or path.suffix.lower() not in IMAGE_EXTS:
            continue
        rel = path.relative_to(evidence)
        if 'visual-diff' in rel.parts:
            continue
        rows.append(infer_image_meta(path, root))
    return rows


def pick_existing(root, candidates):
    checks = []
    chosen = None
    for rel in candidates:
        path = root / rel
        exists = path.is_file()
        checks.append({'path': rel, 'exists': exists})
        if chosen is None and exists:
            chosen = rel
    return chosen, checks


def round_float(value, digits=6):
    return round(float(value), digits)


def severity_for(ratio):
    if ratio < 0.03:
        return 'minor'
    if ratio < 0.15:
        return 'moderate'
    return 'major'


def load_mask_config(root, fp=None):
    """G4：加载动态区域遮罩配置。默认 tools/visual_masks.json。

    结构：{"<target_id 或 page_key>": [{"x":0.0,"y":0.0,"w":1.0,"h":0.08, "label":"顶部期号条"}, ...]}
    坐标默认按图片宽高比例（0..1）；任意值 >1 时按绝对像素解释。
    """
    path = Path(fp) if fp else root / 'tools' / 'visual_masks.json'
    if not path.exists():
        return {}
    try:
        data = json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def masks_for_target(config, target):
    if not config or not isinstance(target, dict):
        return []
    out = []
    for key in (target.get('id'), target.get('page_key'), '%s-%s' % (target.get('end'), target.get('page_key'))):
        rows = config.get(key)
        if isinstance(rows, list):
            out.extend(rows)
    return [x for x in out if isinstance(x, dict)]


def mask_rect_pixels(rect, width, height):
    try:
        x, y, w, h = float(rect.get('x', 0)), float(rect.get('y', 0)), float(rect.get('w', 0)), float(rect.get('h', 0))
    except Exception:
        return None
    # 任意分量 >1 视为绝对像素，否则按比例换算。
    if max(abs(x), abs(y), abs(w), abs(h)) <= 1.0:
        x, w = x * width, w * width
        y, h = y * height, h * height
    x0 = max(0, min(width, int(round(x)))); y0 = max(0, min(height, int(round(y))))
    x1 = max(0, min(width, int(round(x + w)))); y1 = max(0, min(height, int(round(y + h))))
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


def apply_masks(images, width, height, masks):
    """把动态噪声区域在待比较图上填充为中性色，返回有效遮罩矩形列表。"""
    rects = []
    if not masks:
        return rects
    from PIL import ImageDraw
    for rect in masks:
        box = mask_rect_pixels(rect, width, height)
        if not box:
            continue
        rects.append({'rect': list(box), 'label': str(rect.get('label') or '')})
        for im in images:
            ImageDraw.Draw(im).rectangle(box, fill=(128, 128, 128))
    return rects


def regional_diff_grid(diff_lum, width, height, threshold, cols=4, rows=6):
    """区域化 diff：把重叠区划分为 cols x rows 网格，逐格计算差异像素占比。

    动态噪声通常集中在顶部期号/倒计时条或局部数据区；结构差异则分布在中部主体网格。
    逐格占比让结果能定位差异区域而不是只有一个全局数字。
    """
    out = []
    if width <= 0 or height <= 0:
        return out
    cw = max(1, width // cols); ch = max(1, height // rows)
    for gy in range(rows):
        for gx in range(cols):
            x0 = gx * cw; y0 = gy * ch
            x1 = width if gx == cols - 1 else min(width, x0 + cw)
            y1 = height if gy == rows - 1 else min(height, y0 + ch)
            if x1 <= x0 or y1 <= y0:
                continue
            cell = diff_lum.crop((x0, y0, x1, y1))
            hist = cell.histogram()
            pixels = (x1 - x0) * (y1 - y0)
            count = sum(hist[threshold + 1:])
            out.append({'grid_x': gx, 'grid_y': gy, 'rect': [x0, y0, x1, y1],
                        'diff_pixel_ratio': round_float(count / pixels, 6), 'diff_pixel_count': count})
    return out


def compare_images(root, real_rel, local_rel, diff_dir, target_id, threshold, masks=None):
    real_path = root / real_rel
    local_path = root / local_rel
    out = {
        'real_path': real_rel,
        'local_path': local_rel,
        'status': 'unable_compare',
        'conclusion': '无法比较',
        'notes': [],
    }
    if not PIL_AVAILABLE:
        out['notes'].append('Pillow 不可用；按工单要求仅能做尺寸/哈希盘点，不能计算像素差异。')
        return out
    try:
        real_im = Image.open(real_path).convert('RGB')
        local_im = Image.open(local_path).convert('RGB')
    except Exception as exc:
        out['notes'].append('图片读取失败：%s' % exc)
        return out

    real_size = list(real_im.size)
    local_size = list(local_im.size)
    width = min(real_im.width, local_im.width)
    height = min(real_im.height, local_im.height)
    out['real_size'] = real_size
    out['local_size'] = local_size
    if width <= 0 or height <= 0:
        out['notes'].append('图片尺寸为空，无法比较。')
        return out

    alignment = 'same_size'
    if real_im.size != local_im.size:
        alignment = 'top_left_crop_to_overlap'
        out['notes'].append('尺寸不一致，已按左上角对齐并裁剪到重叠区域；不直接判失败。')
    real_crop = real_im.crop((0, 0, width, height))
    local_crop = local_im.crop((0, 0, width, height))
    masked_rects = apply_masks([real_crop, local_crop], width, height, masks or [])
    if masked_rects:
        out['notes'].append('已遮罩 %d 个动态噪声区域后比较（期号/倒计时/余额等），diff 聚焦结构差异。' % len(masked_rects))
    diff = ImageChops.difference(real_crop, local_crop)
    pixels = width * height
    hist = diff.histogram()
    channel_means = []
    for idx in range(3):
        band_hist = hist[idx * 256:(idx + 1) * 256]
        channel_means.append(sum(value * count for value, count in enumerate(band_hist)) / pixels)
    mean_abs_diff = sum(channel_means) / len(channel_means)
    lum = diff.convert('L')
    lum_hist = lum.histogram()
    diff_count = sum(lum_hist[threshold + 1:])
    diff_ratio = diff_count / pixels
    mask = lum.point(lambda value: 255 if value > threshold else 0)
    bbox = mask.getbbox()
    grid = regional_diff_grid(lum, width, height, threshold)

    diff_dir.mkdir(parents=True, exist_ok=True)
    diff_path = diff_dir / ('%s.diff.png' % target_id)
    gray = local_crop.convert('L').convert('RGB')
    base = Image.blend(gray, local_crop, 0.35)
    red = Image.new('RGB', base.size, (255, 0, 0))
    base.paste(red, (0, 0), mask)
    base.save(diff_path)

    try:
        diff_image = diff_path.relative_to(root).as_posix()
    except ValueError:
        diff_image = str(diff_path)

    exact_same = sha256_file(real_path) == sha256_file(local_path)
    similar = exact_same or (diff_ratio <= SIMILAR_MAX_RATIO and mean_abs_diff <= SIMILAR_MAX_MEAN_DIFF)
    status = 'similar' if similar else 'visual_difference'
    out.update({
        'status': status,
        'conclusion': '高度相似' if similar else '视觉差异',
        'severity': 'near_identical' if similar else severity_for(diff_ratio),
        'alignment': alignment,
        'compared_width': width,
        'compared_height': height,
        'compared_pixels': pixels,
        'metrics': {
            'mean_absolute_channel_diff': [round_float(x, 4) for x in channel_means],
            'mean_absolute_rgb_diff': round_float(mean_abs_diff, 4),
            'diff_pixel_ratio': round_float(diff_ratio, 6),
            'diff_pixel_count': diff_count,
            'diff_threshold_luminance': threshold,
            'diff_bbox': list(bbox) if bbox else None,
            'sha256_identical': exact_same,
        },
        'masked_regions': masked_rects,
        'regional_diff': grid,
        'diff_image': diff_image,
    })
    return out


def load_alignment(root):
    path = root / 'docs/daxin-map/alignment-inventory.json'
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except Exception:
        return {'pages': []}


def alignment_row_for(inv, end, game_id, key):
    for row in inv.get('pages', []):
        if row.get('end') == end and str(row.get('game_id')) == str(game_id) and row.get('key') == key:
            return row
    return None


def compare_targets(root, _inventory_rows, diff_dir, threshold, mask_config=None):
    inv = load_alignment(root)
    results = []
    for target in TARGETS:
        real_rel, real_checks = pick_existing(root, target.get('real_candidates', []))
        local_rel, local_checks = pick_existing(root, target.get('local_candidates', []))
        row = {
            'id': target['id'],
            'priority': target['priority'],
            'end': target['end'],
            'game_id': target['game_id'],
            'page_key': target['page_key'],
            'title': target['title'],
            'real_note': target.get('real_note'),
            'local_note': target.get('local_note'),
            'review_note': target.get('review_note'),
            'real_candidates': real_checks,
            'local_candidates': local_checks,
        }
        align = alignment_row_for(inv, target['end'], target['game_id'], target['page_key'])
        if align:
            row['alignment_inventory'] = {
                'template': align.get('template'),
                'api': align.get('api'),
                'visual_state': (align.get('visual') or {}).get('state'),
                'runtime_state': (align.get('browser') or {}).get('state'),
            }
        if not real_rel and not local_rel:
            row.update({
                'status': 'missing_both',
                'conclusion': '缺真实基线和本地截图',
                'real_path': None,
                'local_path': None,
                'notes': ['真实截图和本地截图都缺失。'],
            })
        elif not real_rel:
            row.update({
                'status': 'missing_real_baseline',
                'conclusion': '缺真实基线',
                'real_path': None,
                'local_path': local_rel,
                'notes': ['本地截图存在，但没有语义确认一致的真实页面截图；不做伪造对比。'],
            })
        elif not local_rel:
            row.update({
                'status': 'missing_local_screenshot',
                'conclusion': '缺本地截图',
                'real_path': real_rel,
                'local_path': None,
                'notes': ['真实基线存在，但没有语义确认一致的本地页面截图。'],
            })
        else:
            masks = masks_for_target(mask_config or {}, target)
            row.update(compare_images(root, real_rel, local_rel, diff_dir, target['id'], threshold, masks=masks))
        results.append(row)
    return results


def inventory_summary(rows):
    return {
        'total': len(rows),
        'by_scope': dict(sorted(Counter(row['scope'] for row in rows).items())),
        'unique_sha256_by_scope': {
            scope: len({row['sha256'] for row in rows if row['scope'] == scope})
            for scope in sorted(set(row['scope'] for row in rows))
        },
        'by_kind': dict(sorted(Counter(row['kind'] for row in rows).items())),
        'by_scope_kind': {
            scope: dict(sorted(Counter(row['kind'] for row in rows if row['scope'] == scope).items()))
            for scope in sorted(set(row['scope'] for row in rows))
        },
        'by_end': dict(sorted(Counter(row['end'] or 'unknown' for row in rows).items())),
        'by_game': dict(sorted(Counter(row['game_id'] or 'unknown' for row in rows).items())),
        'unreadable': [row['path'] for row in rows if row.get('read_error')],
    }


def scan_screenshot_collisions(root):
    collisions = []
    evidence = root / 'capture-evidence'
    for index_path in sorted(evidence.glob('*/index.jsonl')):
        by_file = {}
        try:
            lines = index_path.read_text(encoding='utf-8').splitlines()
        except Exception:
            continue
        for line in lines:
            try:
                row = json.loads(line)
            except Exception:
                continue
            if row.get('kind') != 'screenshot' or not row.get('file'):
                continue
            by_file.setdefault(row['file'], set()).add(row.get('name') or '')
        for file_name, names in sorted(by_file.items()):
            if len(names) > 1:
                collisions.append({
                    'capture': index_path.parent.name,
                    'file': file_name,
                    'screenshot_names': sorted(names),
                    'count': len(names),
                    'impact': '同一文件被多个截图名覆盖，现存图片只能代表最后一次写入，不能作为逐路由基线。',
                })
    return collisions


def infer_member_default_pairings(root):
    rows = []
    for gid in sorted(DEFAULT_MEMBER_ROUTES):
        key, label = DEFAULT_MEMBER_ROUTES[gid]
        real_rel = 'capture-evidence/member-pc/shots/pc-open.png' if gid == '2001' else 'capture-evidence/member-pc/shots/pc-game%s-open.png' % gid
        if gid == '2001' and key == 'liangm' and (root / 'capture-evidence/local-verification/member/2001/liangm.png').is_file():
            local_rel = 'capture-evidence/local-verification/member/2001/liangm.png'
        else:
            local_rel = 'capture-evidence/local-verification/page-audit/member/%s/%s/page.png' % (gid, key)
        real_exists = (root / real_rel).is_file()
        local_exists = (root / local_rel).is_file()
        status = 'pairable_candidate' if real_exists and local_exists else ('missing_real_baseline' if local_exists else 'missing_local_screenshot')
        rows.append({
            'end': 'member',
            'game_id': gid,
            'page_key': key,
            'title': '会员 %s 默认%s页' % (gid, label),
            'real_path': real_rel if real_exists else None,
            'local_path': local_rel if local_exists else None,
            'status': status,
            'confidence': 'representative_manual_confirmed' if gid in {'2001', '2102', '2202', '2300'} else 'inferred_needs_manual_review',
            'note': '按“打开游戏后的默认 hash”推断；代表页已人工看图确认，其余游戏只作为候选配对。',
        })
    return rows


def inventory_gap_analysis(rows):
    def count(pred):
        return sum(1 for row in rows if pred(row))
    local_entry = count(lambda r: r['scope'] == 'local' and r['kind'] == 'local_entry')
    real_entry = count(lambda r: r['scope'] == 'real' and ('entry' in r['path'].lower() or 'testspeed' in r['path'].lower()))
    real_login_probe = count(lambda r: r['scope'] == 'real' and r['kind'] == 'real_login_probe')
    real_h5 = count(lambda r: r['scope'] == 'real' and (r['source_capture'].startswith('member-h5') or r['path'].startswith('member-h5')))
    local_h5 = count(lambda r: r['scope'] == 'local' and ('h5' in r['path'].lower() or 'h5' in r['source_capture'].lower()))
    agent_real_game_open = count(lambda r: r['scope'] == 'real' and r['end'] == 'agent' and r['kind'] == 'real_game_open')
    agent_local_routes = count(lambda r: r['scope'] == 'local' and r['end'] == 'agent' and r['kind'] in ('local_page_audit_route', 'local_curated_route'))
    member_local_routes = count(lambda r: r['scope'] == 'local' and r['end'] == 'member' and r['kind'] in ('local_page_audit_route', 'local_curated_route'))
    entry_gap = '本地有入口/测速/登录流程截图，但现有真实证据主要是 HTML/网络响应，缺同步骤真实整屏截图。' if local_entry and not real_entry else '入口截图可作进一步人工配对。'
    if real_login_probe:
        entry_gap += '另有 %d 张 login probe 属于风控排查截图，不等同正常入口流程基线。' % real_login_probe
    return {
        'entry': {
            'real_entry_screenshots': real_entry,
            'real_login_probe_screenshots': real_login_probe,
            'local_entry_screenshots': local_entry,
            'gap': entry_gap,
        },
        'h5': {
            'real_h5_screenshots': real_h5,
            'local_h5_screenshots': local_h5,
            'gap': '真实 H5 打开/游戏截图存在，但本地验证集没有 H5 截图，全部不能配对。' if real_h5 and not local_h5 else 'H5 截图可进一步配对。',
        },
        'agent_pc': {
            'real_game_open_screenshots': agent_real_game_open,
            'local_route_screenshots': agent_local_routes,
            'gap': '代理真实截图主要是游戏打开后的默认画面；本地大多是明确 hash 的子路由截图，二者不能自动按游戏号配对。',
        },
        'member_pc': {
            'local_route_screenshots': member_local_routes,
            'gap': '会员 page-audit 覆盖大量子路由，但真实侧目前只有游戏默认打开画面和少量被覆盖的导航截图，非默认子路由普遍缺真实基线。',
        },
    }


def result_summary(results):
    statuses = Counter(row['status'] for row in results)
    return {
        'target_count': len(results),
        'compared_count': sum(1 for row in results if row.get('metrics')),
        'pairable_count': sum(1 for row in results if row.get('real_path') and row.get('local_path')),
        'missing_real_baseline_count': statuses.get('missing_real_baseline', 0),
        'missing_local_screenshot_count': statuses.get('missing_local_screenshot', 0),
        'missing_both_count': statuses.get('missing_both', 0),
        'visual_difference_count': statuses.get('visual_difference', 0),
        'similar_count': statuses.get('similar', 0),
        'unable_compare_count': statuses.get('unable_compare', 0),
        'by_status': dict(sorted(statuses.items())),
    }


def fmt_metric(row):
    if not row.get('metrics'):
        return '—'
    m = row['metrics']
    return '差异像素 %.2f%%，平均色差 %.2f' % (m['diff_pixel_ratio'] * 100, m['mean_absolute_rgb_diff'])


def build_plan_markdown(result):
    inv = result['inventory']['summary']
    summary = result['summary']
    compared = [row for row in result['representative_results'] if row.get('metrics')]
    missing_real = [row for row in result['representative_results'] if row['status'] == 'missing_real_baseline']
    missing_local = [row for row in result['representative_results'] if row['status'] == 'missing_local_screenshot']
    lines = []
    lines.append('# 视觉基线与差异补拍计划')
    lines.append('')
    lines.append('本计划由 `tools/visual_diff.py` 生成；只使用现有证据文件，不访问真实站、不重启本地服务。')
    lines.append('')
    lines.append('## 1. 现有截图盘点')
    lines.append('')
    lines.append('- 真实证据截图：%d 张（唯一内容 %d 张）；本地验证截图：%d 张（唯一内容 %d 张）。' % (
        inv['by_scope'].get('real', 0), inv.get('unique_sha256_by_scope', {}).get('real', 0),
        inv['by_scope'].get('local', 0), inv.get('unique_sha256_by_scope', {}).get('local', 0)))
    lines.append('- 真实截图类型：%s。' % '、'.join('%s %d' % (k, v) for k, v in sorted(inv['by_scope_kind'].get('real', {}).items())))
    lines.append('- 本地截图类型：%s。' % '、'.join('%s %d' % (k, v) for k, v in sorted(inv['by_scope_kind'].get('local', {}).items())))
    lines.append('- 注意：`alignment-inventory` 里的 `game_shot` 只是“打开某游戏后的整屏证据”，不能自动当成任意子路由的页面级视觉基线；必须语义确认 hash/标签相同后才可配对。')
    if inv['by_scope_kind'].get('real', {}).get('real_named_route_unconfirmed'):
        lines.append('- 有 %d 张真实截图文件名带路由但内容未经语义确认，标记为 `real_named_route_unconfirmed`，不参与自动配对。' % inv['by_scope_kind']['real']['real_named_route_unconfirmed'])
    collisions = result.get('screenshot_file_collisions') or []
    if collisions:
        lines.append('- 发现 %d 组真实截图文件名覆盖冲突；例如 `%s` 被 %d 个不同导航名重复写入，现存图不能当作逐路由证据。' % (
            len(collisions), collisions[0]['capture'] + '/' + collisions[0]['file'], collisions[0]['count']))
    lines.append('')
    lines.append('### 库存级可配对候选与结构性缺口')
    lines.append('')
    candidate_rows = result.get('inferred_member_default_pairings') or []
    candidate_count = sum(1 for row in candidate_rows if row['status'] == 'pairable_candidate')
    lines.append('- 会员 PC 游戏“默认打开页”候选真实/本地配对覆盖 %d/%d；其中 2001/2102/2202/2300 已纳入代表页人工确认，其余仍需人工复核默认 hash。' % (candidate_count, len(candidate_rows)))
    for row in candidate_rows:
        lines.append('  - %s：真实 `%s` vs 本地 `%s`（%s）。' % (row['title'], row.get('real_path') or '缺', row.get('local_path') or '缺', row['confidence']))
    gaps = result.get('inventory_gaps') or {}
    if gaps:
        lines.append('- 入口流程：%s' % gaps['entry']['gap'])
        lines.append('- H5：%s' % gaps['h5']['gap'])
        lines.append('- 代理 PC：%s' % gaps['agent_pc']['gap'])
        lines.append('- 会员 PC 子路由：%s' % gaps['member_pc']['gap'])
    lines.append('')
    lines.append('## 2. 代表页配对总览')
    lines.append('')
    lines.append('- 代表目标 %d 个；语义可配对 %d 个；已计算像素差异 %d 个；缺真实基线 %d 个；缺本地截图 %d 个；无法比较 %d 个。' % (
        summary['target_count'], summary['pairable_count'], summary['compared_count'],
        summary['missing_real_baseline_count'], summary['missing_local_screenshot_count'], summary['unable_compare_count']))
    lines.append('- 结论只表示截图差异，不等于验收失败：期号、倒计时、开奖号码、余额、注单、公告和弹窗都属于动态噪声。')
    lines.append('')
    lines.append('| 优先级 | 代表页 | 状态 | 指标 | 真实图 | 本地图 | 差异图 |')
    lines.append('|---|---|---|---|---|---|---|')
    for row in result['representative_results']:
        lines.append('| %s | %s | %s | %s | `%s` | `%s` | `%s` |' % (
            row['priority'], row['title'], row['conclusion'], fmt_metric(row),
            row.get('real_path') or '缺', row.get('local_path') or '缺', row.get('diff_image') or '—'))
    lines.append('')
    lines.append('## 3. 当前可配对页面')
    lines.append('')
    if compared:
        for row in compared:
            lines.append('- **%s**：%s；尺寸真实 %sx%s / 本地 %sx%s；对齐方式 `%s`；差异图 `%s`。' % (
                row['title'], row['conclusion'],
                row['real_size'][0], row['real_size'][1], row['local_size'][0], row['local_size'][1],
                row['alignment'], row['diff_image']))
            if row.get('review_note'):
                lines.append('  - 复核提示：%s' % row['review_note'])
    else:
        lines.append('- 当前没有可计算的页面级配对。')
    lines.append('')
    lines.append('## 4. 缺基线清单')
    lines.append('')
    lines.append('### 缺真实基线')
    if missing_real:
        for row in missing_real:
            lines.append('- **%s %s**（%s）：本地图 `%s`；原因：%s' % (
                row['priority'], row['title'], row['id'], row.get('local_path'), row.get('real_note')))
    else:
        lines.append('- 无。')
    lines.append('')
    lines.append('### 缺本地截图')
    if missing_local:
        for row in missing_local:
            lines.append('- **%s %s**（%s）：真实图 `%s`。' % (row['priority'], row['title'], row['id'], row.get('real_path')))
    else:
        lines.append('- 代表页范围内无；但本地 page-audit 里若有新增路由，仍需按同一规则补页面级截图。')
    lines.append('')
    lines.append('## 5. 补拍优先级')
    lines.append('')
    lines.append('1. **P0 会员 2001 冠亚军组合、方式投**：真实站进入对应 hash 后整屏截图；本地已有对照图，不需要重拍本地。')
    lines.append('2. **P0 代理 2001 即时注单-冠亚和、账户列表**：真实站必须从顶部菜单进入对应业务 hash 后截图；不能用游戏打开后的默认跟投/公告画面冒充。')
    lines.append('3. **P1 会员 2300 鱼虾蟹骰宝**：真实站需点到 `yuxx` 子标签；现有 2300 真实图只是整合页。')
    lines.append('4. **P1/P2 清理弹窗口径**：对含测速或参数错误弹窗的页面，未来补拍应同时记录“打开即拍”和“关闭弹窗后裸页面”两张，避免把弹窗差异误判成布局差异。')
    lines.append('5. **P2 扩展到代理 2102/2202/2300 特色即时注单/账户页**：现有真实代理截图大多是游戏打开画面，不足以证明具体子路由。')
    lines.append('6. **P2 全量扩展**：本地已有 page-audit 路由截图 433 张，可按本工具的 target 清单逐步扩展；但每次真实取证仍需遵守低频、单会话少敏感模块、抓完登出的风控纪律。')
    lines.append('')
    lines.append('## 6. 复跑方法与结果口径')
    lines.append('')
    lines.append('```bash')
    lines.append('cd /opt/workspaces/other-project')
    lines.append('python3 tools/visual_diff.py')
    lines.append('```')
    lines.append('')
    lines.append('- 输出 JSON：`docs/daxin-map/visual-diff-results.json`。')
    lines.append('- 差异图：`capture-evidence/local-verification/visual-diff/*.diff.png`，红色像素为超过亮度阈值的差异点。')
    lines.append('- 尺寸不一致时按左上角对齐并裁剪重叠区，JSON 的 `alignment` 会记录，不直接判失败。')
    lines.append('- Pillow 不可用时工具不会安装依赖，只保留尺寸/哈希盘点并把像素比较标为“无法比较”。')
    lines.append('- 动态业务数据会造成文字级差异；人工复核时优先看布局骨架、颜色块、图片缺失、字号和错位，不要把期号/余额/倒计时差异直接当缺陷。')
    lines.append('')
    return '\n'.join(lines)


def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def main(argv=None):
    parser = argparse.ArgumentParser(description='生成视觉截图清单、代表页差异结果和补拍计划。')
    parser.add_argument('--root', default=str(ROOT))
    parser.add_argument('--output-json', default=None)
    parser.add_argument('--plan-output', default=None)
    parser.add_argument('--diff-dir', default=None)
    parser.add_argument('--threshold', type=int, default=24)
    parser.add_argument('--mask-config', default=None, help='动态噪声遮罩配置 JSON；默认 tools/visual_masks.json')
    parser.add_argument('--no-plan', action='store_true')
    args = parser.parse_args(argv)

    root = Path(args.root).resolve()
    output_json = Path(args.output_json) if args.output_json else root / 'docs/daxin-map/visual-diff-results.json'
    plan_output = Path(args.plan_output) if args.plan_output else root / 'docs/daxin-map/visual-baseline-plan.md'
    diff_dir = Path(args.diff_dir) if args.diff_dir else root / 'capture-evidence/local-verification/visual-diff'

    rows = scan_images(root)
    mask_config = load_mask_config(root, args.mask_config)
    results = compare_targets(root, rows, diff_dir, args.threshold, mask_config=mask_config)
    collisions = scan_screenshot_collisions(root)
    default_pairings = infer_member_default_pairings(root)
    gaps = inventory_gap_analysis(rows)
    data = {
        'generated_by': 'tools/visual_diff.py',
        'tool_version': 1,
        'pillow': {'available': PIL_AVAILABLE, 'version': PIL_VERSION},
        'roots': {
            'project': str(root),
            'capture_evidence': str(root / 'capture-evidence'),
            'local_verification': str(root / 'capture-evidence/local-verification'),
        },
        'thresholds': {
            'diff_pixel_luminance_threshold': args.threshold,
            'similar_max_diff_pixel_ratio': SIMILAR_MAX_RATIO,
            'similar_max_mean_absolute_rgb_diff': SIMILAR_MAX_MEAN_DIFF,
        },
        'inventory': {
            'summary': inventory_summary(rows),
            'images': rows,
        },
        'mask_config': {'path': args.mask_config or 'tools/visual_masks.json', 'entries': len(mask_config)},
        'screenshot_file_collisions': collisions,
        'inferred_member_default_pairings': default_pairings,
        'inventory_gaps': gaps,
        'representative_results': results,
        'summary': result_summary(results),
    }
    write_json(output_json, data)
    if not args.no_plan:
        plan_output.parent.mkdir(parents=True, exist_ok=True)
        plan_output.write_text(build_plan_markdown(data), encoding='utf-8')
    print(json.dumps({
        'output_json': str(output_json),
        'plan_output': str(plan_output) if not args.no_plan else None,
        'diff_dir': str(diff_dir),
        'pillow_available': PIL_AVAILABLE,
        'summary': data['summary'],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
