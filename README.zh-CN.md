# Bedrock / Blockbench → Mine-imator 模型桥

一个 DSH Host 插件，安装后注册两个工具：

- `b2m_inspect`：只读检查源模型。
- `b2m_convert`：把基于方块、带逐面 UV 的 Bedrock 或 Blockbench 模型转换为新的 Mine-imator 静态模型包。

## 解决的问题

Blockbench 自带的 Box UV 图集生成器会把面的逻辑像素宽高四舍五入；小于 1 的面会被抬成 1。对逐面 UV 模型，这会放大小面、丢失小方块层，尾巴、耳朵和衣带在 Mine-imator 中可能看起来像散架或被合并了。

本插件不调用那个生成器，而使用 Prism Converter 的逐面光栅化：每个原始方块独立拥有图集区域，直接从原始 PNG 采样，不合并重叠方块。之后还会应用已验证的多轴旋转校正。

## 环境要求

- DSH `^0.3.0-rc.5`。
- Python 3 与 Pillow。安装后，在插件配置行的 `pythonPath` 写入带 Pillow 的 Python 可执行文件，或设置环境变量 `B2M_PYTHON`。
- 仓库默认的 `cordis.patch.yml` 写的是一个本地示例路径；在其他机器上安装时请改成自己的路径，或删除 `pythonPath` 让插件自动探测。

## 安装

克隆本仓库到本地不会自动安装。在 DSH 中把克隆后的目录作为本地插件安装，或交给 DSH 的 `plugin_manager install_bundle` 使用该绝对路径。安装后确认以下工具出现在会话中：

```text
b2m_inspect
b2m_convert
```

## 使用

先调用 `b2m_inspect`，再调用 `b2m_convert`：

```json
{
  "source": "C:/work/model.json",
  "texture": "C:/work/original.png",
  "output": "C:/work/converted/model",
  "name": "model"
}
```

- `source`：单独的 `.json` / `.bbmodel`，或资源 ZIP / 解包目录。
- `texture`：原皮 PNG；独立 JSON 建议明确指定，资源包可自动匹配。
- `output`：必须是**尚不存在**的新目录。
- `name`：输出文件名前缀，可选。
- `index`：多模型文件中的模型索引，默认 `0`。

输出目录包含：

- `<name>.mimodel`：旋转已校正的静态模型。
- `<name>.png`：每个方块独立补丁的新图集；`texture_size` 与 `texture_scale` 描述逻辑尺寸与实际像素尺寸。
- `b2m_report.json`：部件/方块数量、图集尺寸、颜色覆盖、旋转修正统计与 SHA-256。

## 保真与限制

插件保留方块身份、枢轴层级、逐面 UV 采样、负向 UV 边界和小数方块缩放。它是**静态方块模型**转换工具：

- 不转换动画、控制器、Molang、投射物、声音或特殊材质效果。
- 不支持多边形网格、非方块形状、加密/受保护的 YSM。
- 原皮中未被任何 UV 引用的颜色不会进入新图集。
- 每个方块独立分配区域，图集增长较快；输出边长上限为 8192 像素，必要时会报错而不是静默降质。
- 转换后请把 PNG 与模型一起保留，并在 Mine-imator 里重新导入、目视验收。

主流程已在 `winefox_mini` 上实际通过 Mine-imator 目视验证。其他模型仍需针对材质、尺寸和机位进行检查。

## 许可

插件代码采用 Apache License 2.0。`python/PrismConverter.py` 与 `python/PrismTextureMatching.py` 来自 Prism Converter（Apache-2.0），原始许可与通知保存在 `third_party/Prism-Converter/`。Minecraft、Mine-imator、Blockbench、YSM、Prism Converter 的商标和模型资产权利归各自作者所有。
