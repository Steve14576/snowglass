"""批量检查：对所有样本模型跑 build，按同一套判据断言。

为什么要这个脚本：改完工具后"打开一个工程看对不对"不算验收——不可复现、
离手就失效，而且只能覆盖一个实例。这里对 data/models 与 data/gguf/arch_probe
下的每个样本跑同一条流水线，输出一张表。

判据（任一不过就 FAIL）：
  1. 没有张量被重复吸收
  2. 块内张量数 == 模型声明的 tensor_count（说明没丢）
  3. 至少识别出 1 层（有层栈）
  4. 块 id 唯一
  5. build 没有抛断言语（未吸收 / 缺张量）。

用法：uv run --no-project --with numpy --with gguf python scripts/check_models.py
"""
import contextlib
import io
import re
import sys
from argparse import Namespace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import build_topology_gguf as bt  # noqa: E402


def collect() -> list[Path]:
    """样本来源：data/models 下的 safetensors 目录 + data/gguf/arch_probe 下的 GGUF。"""
    models = ROOT / "data" / "models"
    probe = ROOT / "data" / "gguf" / "arch_probe"
    out: list[Path] = []
    if models.is_dir():
        out += [d for d in sorted(models.iterdir())
                if d.is_dir() and any(d.glob("*.safetensors"))]
    if probe.is_dir():
        out += sorted(probe.glob("*.gguf"))
    return out


def check(path: Path) -> tuple[str, list[str], int, int, int, bool]:
    """返回 (arch, problems, layers, blocks, tensors, no_stack)。problems 为空即通过。

    no_stack 不算 problems：无层栈是一个真实的降级状态（CNN 就是这样），
    不是解析失败。但它必须被看见，所以单独返回、单独显示。
    """
    args = Namespace(gguf=path, mmproj=None, profile="generic", compare=None, output=None)
    buffer = io.StringIO()
    try:
        with contextlib.redirect_stdout(buffer):
            doc = bt.build(args)
    except SystemExit:
        # build 内部用 SystemExit 表达“断言失败，不写文件”
        text = buffer.getvalue().strip().splitlines()
        return ("?", [line.strip() for line in text if line.strip()][-1:] or ["build 断言失败"], 0, 0, 0, False)
    except Exception as exc:  # 适配器/解析错误
        return ("?", [f"{type(exc).__name__}: {exc}"], 0, 0, 0, False)

    blocks = doc["blocks"]
    model = doc["model"]
    names = [t["gguf"] for b in blocks for t in b["tensors"]]
    ids = [b["id"] for b in blocks]
    # 未排布的塔（例如 t5 的 encoder）：不算丢失，但必须计入总数
    unarranged = 0
    for note in bt.LAST_NOTES:
        hit = re.search(r"另有 (\d+) 个张量", note)
        if hit:
            unarranged += int(hit.group(1))
    problems: list[str] = []
    if len(names) != len(set(names)):
        problems.append(f"{len(names) - len(set(names))} 个张量被重复吸收")
    if len(names) + unarranged != model["tensor_count"]:
        problems.append(f"块内 {len(names)} + 未排布 {unarranged} != 声明 {model['tensor_count']}")
    if model["n_layers"] <= 0 and not model.get("no_stack"):
        problems.append("未识别出层栈且未标记")
    if len(ids) != len(set(ids)):
        problems.append("块 id 重复")
    return (model["architecture"] or "?", problems, model["n_layers"], len(blocks), len(names),
            bool(model.get("no_stack")))


def main() -> int:
    samples = collect()
    if not samples:
        print("没有样本。先跑 scripts/fetch_hf_tiny.py，或往 data/gguf/arch_probe 放 GGUF。")
        return 1

    print(f"{'模型':<34}{'arch':<10}{'层':>4}{'块':>6}{'张量':>7}  状态")
    print("-" * 78)
    failed = 0
    degraded = 0
    for path in samples:
        arch, problems, layers, blocks, tensors, no_stack = check(path)
        if problems:
            status = "FAIL " + "；".join(problems)[:60]
            failed += 1
        elif no_stack:
            status = "NO-STACK（降级：只能平铺，不能画柱）"
            degraded += 1
        else:
            status = "OK"
        print(f"{path.name:<34}{arch:<10}{layers:>4}{blocks:>6}{tensors:>7}  {status}")
        notes = [n for n in bt.LAST_NOTES if "未排布" in n or "仅排布" in n or "层宽" in n]
        for note in notes:
            print(f"{'':<34}{'':<10}{'':>4}{'':>6}{'':>7}  · {note}")
    print("-" * 78)
    print(f"{len(samples) - failed}/{len(samples)} 解析成功；其中 {degraded} 个降级（无层栈）")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
