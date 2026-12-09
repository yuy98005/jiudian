# WO-04 代表页面视觉基线差异框架

## 角色
你是大信三端本地仿真的视觉验收工程师。目标是建立可重复的截图差异工具和基线清单。

## 工作目录
`/opt/workspaces/other-project`

## 目标
建立代表页面真实站截图 vs 本地截图的差异工具，先覆盖会员/代理核心页面，不追求全站像素级，但必须能定位布局、颜色、缺图、字号、错位。

## 必读
- `PROJECT-NOTES.md`
- `docs/daxin-map/alignment-inventory.json`
- `capture-evidence/` 下现有真实截图
- `capture-evidence/local-verification/` 下本地截图

## 允许修改
只允许新增：
- `tools/visual_diff.py`
- `docs/daxin-map/visual-baseline-plan.md`
- `docs/daxin-map/visual-diff-results.json`
- `capture-evidence/local-verification/visual-diff/`

不要修改业务代码、sim/server/mock、verification-status、alignment inventory、PROJECT-NOTES。

## 任务
1. 盘点现有真实截图和本地截图，列出可配对的页面；明确哪些页面缺少基线。
2. 优先代表页面：
   - 会员 2001 两面盘、冠亚军、方式投
   - 代理 2001 即时注单、账户列表
   - 2102/2202/2300 各一个特色页面
3. 用 Python 实现 `visual_diff.py`：
   - 检查 Pillow 是否可用；不可用则只用标准库做尺寸/哈希，不要安装依赖
   - 输出尺寸、平均色差、差异像素比例、差异图路径
   - 尺寸不一致时先对齐/裁剪并记录，不直接判失败
4. 生成 `visual-baseline-plan.md`，按优先级列出要补拍的真实/本地截图。
5. 如果现有截图无法配对，明确输出“缺真实基线”或“缺本地截图”，不要伪造对比结果。

## 验收
- 工具可重复运行。
- 结果 JSON 包含每对图的路径、尺寸、指标、结论。
- 报告明确区分“视觉差异”“无法比较”“缺基线”。

## 边界
- 不访问真实站。
- 不安装 npm/pip 包。
- 临时文件只放 `/opt/ops/tmp/`。
- 全程中文回复。
