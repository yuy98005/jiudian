#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""G4：视觉工具链增强——截图命名唯一性 + 动态遮罩/区域化 diff。"""
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path('/opt/workspaces/other-project')
sys.path.insert(0, str(ROOT / 'tools'))
import visual_diff  # noqa: E402
import real_evidence_capture as rec  # noqa: E402

try:
    from PIL import Image, ImageDraw
    PIL_OK = True
except Exception:
    PIL_OK = False


def make_image(path, size=(200, 120), noise_rect=None, body_shift=False):
    im = Image.new('RGB', size, (240, 240, 240))
    d = ImageDraw.Draw(im)
    # 结构元素：中部主体块
    xoff = 20 if body_shift else 0
    d.rectangle((40 + xoff, 40, 160 + xoff, 100), fill=(60, 90, 140))
    if noise_rect:
        d.rectangle(noise_rect, fill=(255, 0, 0))
    im.save(path)


@unittest.skipUnless(PIL_OK, 'Pillow required')
class VisualDiffToolchainTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix='g4-visual-test-', dir='/opt/ops/tmp'))

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_evidence_store_dedupes_shot_names(self):
        # 不真正截图：直接调用 unique_path 验证命名唯一性逻辑。
        store = rec.EvidenceStore(self.tmp / 'ev')
        p1, n1 = store.unique_path('shots', 'pc-nav-', '.png')
        p2, n2 = store.unique_path('shots', 'pc-nav-', '.png')
        p3, n3 = store.unique_path('shots', 'pc-nav-', '.png')
        self.assertNotEqual(n1, n2)
        self.assertNotEqual(n2, n3)
        self.assertEqual(n1, 'pc-nav-')
        self.assertEqual(n2, 'pc-nav--2')
        self.assertEqual(n3, 'pc-nav--3')
        # 中文/特殊字符全部塌陷成下划线时也必须唯一（第一轮 pc-nav-_.png 复写问题）。
        a = store.unique_path('shots', 'pc-nav-每日报表', '.png')[1]
        b = store.unique_path('shots', 'pc-nav-即时注单', '.png')[1]
        self.assertNotEqual(a, b)
        store.index_fp.close()

    def test_masking_focuses_diff_on_structure(self):
        real = self.tmp / 'real.png'
        local = self.tmp / 'local.png'
        # 顶部动态条不同（期号/倒计时），主体结构相同。
        make_image(real, noise_rect=(0, 0, 200, 8))
        make_image(local, noise_rect=None)
        masks = [{'x': 0.0, 'y': 0.0, 'w': 1.0, 'h': 0.08, 'label': '顶部动态条'}]

        plain = visual_diff.compare_images(ROOT, str(real), str(local), self.tmp / 'diff1', 't1', 24)
        self.assertEqual(plain['status'], 'visual_difference')
        self.assertGreater(plain['metrics']['diff_pixel_ratio'], 0.0)

        masked = visual_diff.compare_images(ROOT, str(real), str(local), self.tmp / 'diff2', 't2', 24, masks=masks)
        self.assertEqual(masked['status'], 'similar', masked.get('notes'))
        self.assertEqual(len(masked['masked_regions']), 1)
        self.assertTrue(masked['masked_regions'][0]['label'])

    def test_regional_diff_localizes_structural_difference(self):
        real = self.tmp / 'real.png'
        local = self.tmp / 'local.png'
        make_image(real)
        make_image(local, body_shift=True)  # 中部主体块平移 = 结构差异
        out = visual_diff.compare_images(ROOT, str(real), str(local), self.tmp / 'diff3', 't3', 24)
        self.assertEqual(out['status'], 'visual_difference')
        grid = out['regional_diff']
        self.assertEqual(len(grid), 24)  # 4 cols x 6 rows
        # 顶部网格行差异应小于含主体结构的中部行：验证区域化 diff 能定位差异。
        top = [c for c in grid if c['grid_y'] == 0]
        mid = [c for c in grid if c['grid_y'] in (2, 3)]
        self.assertLess(max(c['diff_pixel_ratio'] for c in top), max(c['diff_pixel_ratio'] for c in mid))

    def test_load_mask_config_and_target_lookup(self):
        cfg = visual_diff.load_mask_config(ROOT)
        self.assertIn('member-2001-liangm', cfg)
        rows = visual_diff.masks_for_target(cfg, {'id': 'member-2001-liangm', 'page_key': 'liangm'})
        self.assertTrue(rows)
        self.assertTrue(all('x' in r and 'w' in r for r in rows))


if __name__ == '__main__':
    unittest.main(verbosity=2)
