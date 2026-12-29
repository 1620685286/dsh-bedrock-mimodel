"""Backend for the DSH Bedrock -> Mine-imator bridge.

Uses Prism Converter's per-face rasteriser instead of Blockbench's quantising
Box UV generator, then applies the verified conversion of multi-axis rotations.
"""
from __future__ import annotations

import argparse
import collections
import hashlib
import json
import pathlib
import shutil
import sys
import traceback

from PIL import Image

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import PrismConverter as P
import rotation_fix as R


def dump(value):
    print(json.dumps(value, ensure_ascii=False))


def opaque_palette(image):
    return {rgba for rgba in image.convert("RGBA").getdata() if rgba[3] > 0}


def inspect_model(source, record):
    label = P.normalize_model(record)
    name, resolution, groups, warnings = label
    cubes = [c for g in groups for c in g["cubes"]]
    uv_kinds = collections.Counter(
        "per-face" if isinstance(c.get("uv"), dict) else "box" for c in cubes
    )
    return {
        "label": record.get("label", name),
        "kind": record.get("kind"),
        "file": record.get("file"),
        "name": name,
        "texture_resolution": resolution,
        "parts": len(groups),
        "cubes": len(cubes),
        "rotated_cubes": sum(bool(c.get("rotation")) for c in cubes),
        "inflated_cubes": sum(bool(c.get("inflate")) for c in cubes),
        "uv": dict(uv_kinds),
        "warnings": warnings,
    }


def cmd_inspect(args):
    path = pathlib.Path(args.source).expanduser().resolve()
    if not path.exists():
        raise ValueError("Source does not exist: " + str(path))
    if path.is_file():
        head = path.read_bytes()[:16]
        if head.startswith(b"\xef\xbb\xbfYSGP") or head.startswith(b"YSGP"):
            raise ValueError("Encrypted/protected YSM payloads are not supported. Use an unencrypted Bedrock/Blockbench source.")
    source = P.ModelSource(path)
    result = {
        "source": str(source.path),
        "kind": "zip" if source.archive else ("folder" if path.is_dir() else "file"),
        "models": [inspect_model(source, m) for m in source.models],
        "textures": source.textures[:200],
        "texture_count": len(source.textures),
        "warnings": source.warnings[:50],
    }
    dump(result)


def cmd_convert(args):
    path = pathlib.Path(args.source).expanduser().resolve()
    out = pathlib.Path(args.output).expanduser().resolve()
    texture_path = pathlib.Path(args.texture).expanduser().resolve() if args.texture else None
    if not path.exists():
        raise ValueError("Source does not exist: " + str(path))
    if texture_path is not None and not texture_path.is_file():
        raise ValueError("Texture does not exist: " + str(texture_path))
    if out.exists():
        raise ValueError("Output path already exists; choose a new directory: " + str(out))
    if path.is_file():
        head = path.read_bytes()[:16]
        if head.startswith(b"\xef\xbb\xbfYSGP") or head.startswith(b"YSGP"):
            raise ValueError("Encrypted/protected YSM payloads are not supported.")

    source = P.ModelSource(path)
    index = args.index
    if index < 0 or index >= len(source.models):
        raise ValueError(f"Model index {index} is out of range; source has {len(source.models)} model(s)")
    record = source.models[index]
    name = args.name or P.validate_export_name(
        path.stem if path.is_file() and path.suffix.lower() in (".json", ".bbmodel") else out.name
    )

    # Palette is diagnostic only: unreferenced source colours need not be copied.
    src_textures = P.load_model_textures(source, index, texture_path=texture_path)
    source_colors = opaque_palette(src_textures[0])

    report = P.convert_model(source, index, out, texture_path=texture_path, export_name=name)
    model_path = out / (name + ".mimodel")
    texture_path_out = out / (name + "_texture.png")
    model = json.loads(model_path.read_text(encoding="utf-8"))
    rotation_stats = None
    if not args.no_rotation_fix:
        rotation_stats = R.convert(model)
    model["name"] = name
    model["texture"] = name + ".png"
    model_path.write_text(json.dumps(model, ensure_ascii=False, indent="\t"), encoding="utf-8")
    final_texture = out / (name + ".png")
    texture_path_out.replace(final_texture)

    atlas = Image.open(final_texture)
    atlas.load()
    atlas_rgba = atlas.convert("RGBA")
    atlas_colors = opaque_palette(atlas_rgba)
    stacks = list(model.get("parts", []))
    shapes = []
    while stacks:
        part = stacks.pop()
        stacks.extend(part.get("parts", []) or [])
        shapes.extend(part.get("shapes", []) or [])
    scale = model.get("texture_scale", 1)
    declared = model.get("texture_size", [0, 0])
    size_ok = (
        all(abs(actual - expected * scale) < 1e-4 for actual, expected in zip(atlas.size, declared))
    )
    report.update(
        {
            "model_file": model_path.name,
            "texture_file": final_texture.name,
            "source_cubes": len(shapes),
            "exported_shapes": len(shapes),
            "shape_count_matches": len(shapes) == report["cubes"],
            "texture_pixels": list(atlas.size),
            "texture_size": declared,
            "texture_scale": scale,
            "texture_size_consistent": size_ok,
            "source_palette_colors": len(source_colors),
            "atlas_palette_colors": len(atlas_colors),
            "source_colors_not_in_atlas": len(source_colors - atlas_colors),
            "rotation_fix": rotation_stats,
            "model_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
            "texture_sha256": hashlib.sha256(final_texture.read_bytes()).hexdigest(),
        }
    )
    if not report["shape_count_matches"] or not size_ok or not shapes:
        raise ValueError("Self-check failed: shape count or texture dimensions are inconsistent")
    # Replace Prism's filename-specific readme and raw report with a canonical report.
    for extra in ("conversion.json", "Read me.txt"):
        p = out / extra
        if p.exists():
            p.unlink()
    (out / "b2m_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    dump(report)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("inspect")
    p.add_argument("--source", required=True)
    p.set_defaults(func=cmd_inspect)
    p = sub.add_parser("convert")
    p.add_argument("--source", required=True)
    p.add_argument("--output", required=True)
    p.add_argument("--texture")
    p.add_argument("--name")
    p.add_argument("--index", type=int, default=0)
    p.add_argument("--no-rotation-fix", action="store_true")
    p.set_defaults(func=cmd_convert)
    args = parser.parse_args()
    try:
        args.func(args)
    except Exception as exc:
        if getattr(args, "debug", False):
            traceback.print_exc()
        else:
            print(json.dumps({"error": str(exc), "type": type(exc).__name__}, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)


if __name__ == "__main__":
    main()
