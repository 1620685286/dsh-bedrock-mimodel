#!/usr/bin/env python3
"""修正官方 Mine-imator Model Exporter 1.0.2 对多轴欧拉角的错误映射。

输入必须是 Blockbench 5.2.4 原生读入原版 Bedrock geometry 后，由官方
Mine-imator Model Exporter 1.0.2 导出的 .mimodel。此脚本不回读旧自制模型。

数学依据（2026-12-22 在本机 Mine-imator 2.0.2 用红/绿/蓝三轴标尺实测）：
* Blockbench 5.2.4 的 Cube.mesh / Group.mesh 欧拉顺序为 Three.js 'ZYX'，
  即矩阵 Rz(z)·Ry(y)·Rx(x)（不是 Rx·Ry·Rz！已对全部 408 方块和 181 组实际
  mesh.matrix 逐项核对，最大误差约 5.6e-16）；
* Mine-imator 的 rotation=[x,y,z] 实际矩阵为 Ry(y)·Rx(x)·Rz(z)（彩色三轴
  探针实测）；
* 导出插件只将 x、z 角度取反，对单轴正确，但多轴不等价。

因此先把“插件角度”还原为 Blockbench 角度，再把目标旋转映射到镜像空间
N = C·BB·C（C=diag(-1,1,-1)，对应坐标 x、z 取反），最后反解为 M 的
[x,y,z]。只修改至少两个轴非零的方块/部件旋转；单轴、零旋转、平移、UV、
镜像标志和部件层级保持官方输出不变。不解析或修改源 jar/原版几何。
"""
from __future__ import annotations

import argparse
import json
import math
import re
from pathlib import Path


def mat_mul(a, b):
    return [[sum(a[i][k] * b[k][j] for k in range(3)) for j in range(3)] for i in range(3)]


def rot(axis, deg):
    c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
    if axis == "x":
        return [[1, 0, 0], [0, c, -s], [0, s, c]]
    if axis == "y":
        return [[c, 0, s], [0, 1, 0], [-s, 0, c]]
    return [[c, -s, 0], [s, c, 0], [0, 0, 1]]


def m_matrix(r):
    """实际 Mine-imator 2.0.2 旋转矩阵（已用探针实测）。"""
    return mat_mul(rot("y", r[1]), mat_mul(rot("x", r[0]), rot("z", r[2])))


def bb_matrix(r):
    """Blockbench 的 Cube/Group mesh 顺序 'ZYX'：Rz(z)·Ry(y)·Rx(x)。"""
    return mat_mul(rot("z", r[2]), mat_mul(rot("y", r[1]), rot("x", r[0])))


def transpose(a):
    return [list(row) for row in zip(*a)]


def matrix_difference(a, b):
    return max(abs(a[i][j] - b[i][j]) for i in range(3) for j in range(3))


def map_rotation(official_rot):
    """官方角度 → 等价 Mine-imator YXZ 角度。返回 (新角度, 重建误差)。"""
    # 官方插件 convertSpace: [x,y,z] -> [-x, y, -z]；还原 Blockbench 角度。
    bb = [-official_rot[0], official_rot[1], -official_rot[2]]
    source = bb_matrix(bb)
    c = [-1, 1, -1]
    n = [[c[i] * source[i][j] * c[j] for j in range(3)] for i in range(3)]
    sx = max(-1.0, min(1.0, -n[1][2]))
    if abs(abs(sx) - 1.0) < 1e-9:
        # 万向锁：z 轴不可唯一确定，固定 z=0，仍重建同一个三维旋转。
        gx = math.copysign(90.0, sx)
        gy = math.degrees(math.atan2(-n[2][0], n[0][0]))
        gz = 0.0
    else:
        gx = math.degrees(math.asin(sx))
        gy = math.degrees(math.atan2(n[0][2], n[2][2]))
        gz = math.degrees(math.atan2(n[1][0], n[1][1]))
    g = [round(gx, 6), round(gy, 6), round(gz, 6)]
    # m_matrix(g) 应等于 N。误差由六位小数舍入造成，应在 1e-5 内。
    error = matrix_difference(m_matrix(g), n)
    if error > 2e-5:
        raise ValueError(f"reconstruction error too large: {error} for {official_rot}")
    return g, error


def convert(model):
    stats = {"shapes_changed": 0, "parts_changed": 0, "max_error": 0.0}
    def visit(parts):
        for p in parts or []:
            r = p.get("rotation")
            if r and sum(abs(v) > 1e-8 for v in r) >= 2:
                g, e = map_rotation(r)
                p["rotation"] = g
                stats["parts_changed"] += 1
                stats["max_error"] = max(stats["max_error"], e)
            for s in p.get("shapes") or []:
                r = s.get("rotation")
                if r and sum(abs(v) > 1e-8 for v in r) >= 2:
                    g, e = map_rotation(r)
                    s["rotation"] = g
                    stats["shapes_changed"] += 1
                    stats["max_error"] = max(stats["max_error"], e)
            visit(p.get("parts"))
    visit(model.get("parts"))
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("output")
    args = ap.parse_args()
    model = json.loads(Path(args.input).read_text(encoding="utf-8-sig"))
    stats = convert(model)
    Path(args.output).write_text(json.dumps(model, ensure_ascii=False, indent="\t"), encoding="utf-8")
    print("OK", args.output, stats)


if __name__ == "__main__":
    main()
