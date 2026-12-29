# Bedrock to Mine-imator model bridge

Languages: **English** | [简体中文](README.zh-CN.md)

A DSH Host bundle that registers two tools after installation:

- `b2m_inspect` — read-only source inspection.
- `b2m_convert` — convert a cube-based Bedrock or Blockbench model to a new Mine-imator bundle.

## Why it exists

Blockbench's Box UV texture generator rounds face footprints to integer logical
pixels. For per-face models this can enlarge tiny faces, lose layer detail, and
make tails/ears/small clothing parts look collapsed in Mine-imator. This plugin
does not run that generator. It uses Prism Converter's per-face rasteriser:
each original cube gets its own region, sampled directly from the original PNG
without deduplicating cubes. It then applies the verified multi-axis Euler
correction for Mine-imator.

## Requirements

- DSH `^0.3.0-rc.5`.
- Python 3 with **Pillow** installed. Set `config.pythonPath` in the plugin's
  `cordis.patch.yml` row to that interpreter, or set `B2M_PYTHON`. The bundled
  local patch uses `D:/GPT-SoVITS/venv/Scripts/python.exe`.

## Use

Ask DSH to inspect the source first. A standalone raw Bedrock JSON normally
needs its original PNG supplied explicitly:

```json
{
  "source": "C:/work/model.json",
  "texture": "C:/work/original.png",
  "output": "C:/work/converted/model",
  "name": "model"
}
```

The output directory must not exist. It receives:

- `model.mimodel` — corrected static model for Mine-imator.
- `model.png` — independent per-cube atlas; `texture_size` and `texture_scale`
  describe its logical and actual dimensions.
- `b2m_report.json` — source/exporter counts, palette coverage, rotation stats,
  texture dimensions and SHA-256 hashes.

For a resource ZIP or unpacked pack, `source` can point at the pack and texture
matching can select the PNG. Use `index` for multi-model packs.

## Fidelity and limits

The conversion preserves cube identity, pivot hierarchy, per-face UV sampling,
negative UV bounds and fractional cube dimensions as supported by Prism
Converter. It is for creating a **static** model. Animations, controllers,
Molang, projectiles, sounds, encrypted/protected YSM payloads, polygon meshes
and non-block geometry are not converted. Unreferenced source palette colors
may be absent from the output atlas. Large models can produce atlases up to the
converter's 8192-pixel safety limit. Mine-imator compatibility is format-level:
keep the PNG beside the model and re-import into your project. The pipeline was
validated in Mine-imator with winefox_mini; always visually review a newly
converted model before production use.
