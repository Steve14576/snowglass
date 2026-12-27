# /// script
# requires-python = ">=3.12"
# ///
"""snowglass 内雕背调证据映射。默认离线；--online 可重新抓取核心网页。"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from urllib.request import Request, urlopen


@dataclass(frozen=True)
class Evidence:
    ident: str
    grade: str
    url: str
    claim: str
    quote: str
    tokens: tuple[str, ...] = ()


EVIDENCE = (
    Evidence(
        "XTOOL-MODES", "A", "https://support.xtool.com/article/2716",
        "网格模型可走 Dotting 等模式，PLY 可直接走点云；没有一对象一点的规则。",
        "Dotting uses densely distributed, discrete laser pulses; Point Cloud directly imports your point cloud.",
        ("Dotting", "Point Cloud", "STL"),
    ),
    Evidence(
        "XTOOL-WORKFLOW", "A", "https://support.xtool.com/article/2708",
        "内雕需要材料尺寸、位置、折射率、模型内部定位和加工参数。",
        "Supported 3D Model Formats: STL, OBJ, AMF, 3MF, GLB, PLY; model size recommendation 100MB.",
        ("Supported 3D Model Formats", "100MB"),
    ),
    Evidence(
        "COMMARKER-SURFACES", "A", "https://blog.commarker.com/archives/55567",
        "重叠表面和内部结构可能被当成真实几何，产生额外点或鬼影。",
        "overlapping surfaces, or hollow structures ... Extra random dots ... Ghost shadows; Single-surface; No internal cavities.",
        ("overlapping surfaces", "Single-surface", "No internal cavities"),
    ),
    Evidence(
        "EASYCRYSTAL-POINTS", "A", "http://www.easycrystal.de/eng/software.html",
        "至少一种官方软件明确把模型转换成三维点云和激光文件。",
        "create your own 3D-point-cloud model; Convert the 3D model into a laser file.",
        ("3D-point-cloud", "Convert the 3D model"),
    ),
    Evidence(
        "SCULPFUN-LAYERS", "A", "https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving",
        "该软件明确用同层 XY 点距和相邻层 Z 间距构造点云分层。",
        "XY间距：同一层内相邻坐标点的水平间距；Z间距：相邻两层之间的垂直间距。",
        ("XY", "Z"),
    ),
    Evidence(
        "COCKPIT-POINTS", "A", "https://www.cockpit3d.com/subsurface-laser-engraving-software",
        "该系统用 XYZ 点表示加工数据，并说明设备需要不同点密度和层距。",
        "Each point corresponds to a single focused laser pulse positioned at a specific X, Y, and Z coordinate.",
        ("single focused laser pulse", "X, Y, and Z"),
    ),
    Evidence(
        "IMRA-FOCUS", "A", "https://www.imra.com/applications/transparent-materials-processing",
        "透明材料内部焦点处的吸收可产生三维改性。",
        "The absorption occurring at the focal spot inside the transparent material allows the creation of 3D structures.",
        ("focal spot", "transparent material"),
    ),
    Evidence(
        "RK-CAD-SLICE", "B", "https://rkqgz.com/xzzx",
        "并行检索的官方手册摘录支持 STL/OBJ 生成点云并完成切片；主会话未逐页重抓。",
        "Click [Generate] to generate point cloud data and complete the slice.",
    ),
    Evidence(
        "CRYSTALMARK-WORKFLOW", "A", "https://www.ezcad.com/glass-inner-engraving-control-system-crystalmark-3d/",
        "CrystalMark 3D 是加工控制软件，支持 STL／点云、分层切片、路径和焦点控制；公开页未给材料安全优化算法。",
        "Supports 3D and 2.5D Engraving; Compatible with *.STL and point cloud file formats; Fast Layer Slicing.",
        ("STL", "point cloud", "Layer Slicing"),
    ),
    Evidence(
        "XTOOL-UV-HARDWARE", "A", "https://support.xtool.com/article/2359",
        "F2 Ultra UV 为5W、355±5nm，内雕XY工作区70×70mm。",
        "Working laser: 5 W UV laser; Working laser wavelength: 355 ± 5 nm; Inner engraving work area: 70 mm × 70 mm.",
        ("5 W UV laser", "355 ± 5 nm", "70 mm × 70 mm"),
    ),
    Evidence(
        "XTOOL-CRACK-RISKS", "A", "https://support.xtool.com/article/2708",
        "xTool 官方明确把过密点距、过高功率和过慢速度与能量重叠及内部裂纹联系起来。",
        "Improper Point Spacing & Layer Height; Excessive Laser Power; Overly Slow Engraving Speed; Internal Cracks Inside the Material.",
        ("Improper Point Spacing", "Internal Cracks Inside the Material", "Overly Slow Engraving Speed"),
    ),
    Evidence(
        "HANS-532-THROUGHPUT", "A", "https://cn.hanslaser.net/news_detail/id-437.html",
        "大族官方介绍532nm焦点微爆点工艺，样本设备约2–2.5kHz、每秒约2000–2500点。",
        "通常使用532nm的绿光激光；工作频率约为2-2.5KHz，即每秒能打约2000-2500个点。",
        ("532nm", "2-2.5KHz", "2000-2500"),
    ),
    Evidence(
        "VITRO-WAVELENGTHS-SOFTWARE", "A", "https://www.vitro.de/en/",
        "Vitro 同族系统提供1064/532/355nm，并将点云生成与机器控制分为不同软件。",
        "wavelengths of 1064, 532 and 355 nm; Voxelworx Point cloud creation; VitroMark machine control.",
        ("1064", "Voxelworx", "VitroMark"),
    ),
    Evidence(
        "PERFECTLASER-COMMERCIAL-SAMPLE", "A", "http://www.whjxl.com/shui-jing-diao-ke/pe-dp-0812.html",
        "商业样本标称800×1200×150mm、点距0.07–0.12mm、点大小40–80um、4500dot/s，并保留XP/Win7 32bit支持；不是行业标准。",
        "800*1200*150mm; 雕刻点距0.07-0.12mm; 雕刻点大小40-80um; 最大雕刻速度4500dot/second; Windows XP、win7 32bit.",
        ("0.07-0.12mm", "40-80um", "4500dot/second", "Windows XP"),
    ),
)


def static_checks() -> None:
    ids = [item.ident for item in EVIDENCE]
    assert len(ids) == len(set(ids)), "证据编号重复"
    for item in EVIDENCE:
        assert item.grade in {"A", "B"}
        assert item.url.startswith(("https://", "http://"))
        assert item.claim.strip() and item.quote.strip()
        if item.grade == "A":
            assert item.tokens, f"{item.ident} 缺在线复核关键词"


def online_checks() -> int:
    failures = 0
    for item in EVIDENCE:
        if not item.tokens:
            print(f"SKIP {item.ident}: B 级证据未做自动网页复核")
            continue
        try:
            request = Request(item.url, headers={"User-Agent": "Mozilla/5.0 snowglass-source-check"})
            with urlopen(request, timeout=15) as response:
                text = response.read().decode("utf-8", errors="replace")
            missing = [token for token in item.tokens if token not in text]
            if missing:
                raise ValueError("页面未含关键词 " + repr(missing))
            print(f"OK   {item.ident}: {item.url}")
        except Exception as error:  # 网络失败必须如实列出，不静默写成证据失效
            failures += 1
            print(f"FAIL {item.ident}: {error}")
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--online", action="store_true", help="重新抓取网页；默认只核对证据映射")
    args = parser.parse_args()
    static_checks()
    for item in EVIDENCE:
        print(f"[{item.grade}] {item.ident}\n  {item.claim}\n  {item.url}\n  {item.quote}")
    if not args.online:
        print(f"\n{len(EVIDENCE)} 条证据映射完整；未发起网络请求。")
        return 0
    return 1 if online_checks() else 0


if __name__ == "__main__":
    raise SystemExit(main())
