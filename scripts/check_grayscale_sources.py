# /// script
# requires-python = ">=3.12"
# ///
"""snowglass 内雕灰度背调证据映射（docs/subsurface_grayscale_survey.md）。默认离线；--online 可重新抓取网页。"""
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
    manual: bool = False  # True 表示页面无法直连抓取（登录/连接重置），只能人工归档核对


EVIDENCE = (
    Evidence(
        "G1-POINT-DENSITY", "一手", "https://lasertools.ai/resources/guides/what-is-a-point-cloud",
        "灰度不由点携带，明暗完全来自点密度。",
        "These points carry no colour. Tone and contrast come entirely from point density",
        ("point density",),
    ),
    Evidence(
        "G2-CRYSTAL-STUDIO", "一手", "https://lasertools.ai/resources/guides/crystal-studio-walkthrough",
        "亮度靠沿视线堆叠层数；导出格式穷举且无 intensity 开关。",
        "It stacks several depth layers per point, so brightness builds up along the viewing ray and the whitest areas light every layer",
        ("Portrait layers",),
    ),
    Evidence(
        "G4-SCULPFUN-DWELL", "一手", "https://wiki.sculpfun.com/zh/tutorials/v5/inner-carving",
        "灰度 0-255 映射到每点打点时间，0 档不雕刻；阈值先做二值化。",
        "根据灰度值设置雕刻该点的打点时间…值为0时不雕刻",
        ("XY间距",),
    ),
    Evidence(
        "G5-XTOOL-MODES", "一手", "https://support.xtool.com/article/2716",
        "STL 不能走 Textured/Point Cloud；PLY 走直接点云且只承诺保真导入。",
        "This process directly imports your point cloud, faithfully preserving all details",
        ("Point Cloud",),
    ),
    Evidence(
        "G6-XTOOL-ANGLE", "一手", "https://support.xtool.com/article/2811",
        "纯几何的明暗差来自扫描线与表面的夹角，导致点密度不同。",
        "this angle is larger on the top and bottom surfaces, resulting in relatively sparse points",
        ("relatively sparse points",),
    ),
    Evidence(
        "G8-COMMARKER-TEXTURE", "一手", "https://blog.commarker.com/archives/55567",
        "OBJ 走贴图灰度；STL 无纹理与明暗数据；官方要求单层表面、不得有空腔。",
        "STL only stores basic geometry—no texture or shading data",
        ("OBJ",),
    ),
    Evidence(
        "G9-COMMARKER-GRAY0", "一手", "https://blog.commarker.com/archives/55550",
        "界面里存在按灰度档位命名的打点时间参数。",
        "increase Greyscale 0 Marking Time",
        ("Greyscale 0 Marking Time",),
    ),
    Evidence(
        "G10-CREALITY-GRAY", "一手", "https://wiki.creality.com/zh/laser-engraver/UV-Crystal-Sphere-internal-engraving",
        "默认灰度滤镜，颜色越偏白雕刻越明显。",
        "灰度滤镜",
        ("灰度滤镜",),
    ),
    Evidence(
        "G16-3MF-VOLUMETRIC", "一手", "https://raw.githubusercontent.com/3MFConsortium/spec_volumetric/main/README.md",
        "3MF 体素/隐式扩展已发布，支持体内标量（灰度）场。",
        "additional support for voxel data within 3mf files",
        ("voxel data",),
    ),
    Evidence(
        "G17-DXF-POINT", "一手", "https://paulbourke.net/miscellaneous/crystalengraving/",
        "实机使用的点云 DXF 每点只有 XYZ 组码，无强度字段。",
        "the actual 3D positions of the point are the numbers following the '10', '20', and '30' lines",
        ("POINT",),
    ),
    Evidence(
        "G18-XS-FORMAT", "一手", "https://kerfview.com/xcs-file-format/",
        "xTool 工程文件是对象级功率/速度/次数/密度，没有逐点灰度。",
        "repeat for passes",
        ("repeat for passes",),
    ),
    Evidence(
        "G19-EASYCRYSTAL-PRICE", "一手", "https://www.easycrystal.de/de/konditionen.html",
        "按玻璃坯料尺寸计价，无加工费分项；流程终点是付款。",
        "Glasquader",
        ("Glasquader",),
    ),
    Evidence(
        "G21-COCKPIT-MATERIAL", "一手", "https://www.cockpit3d.com/",
        "坯料按箱卖、批发价需注册；软件订阅制且不绑机。",
        "sold by the case",
        ("sold by the case",),
    ),
    Evidence(
        "G22-VITRO-JOB", "一手", "https://www.vitro.de/en/software/",
        "内雕软件即机器控制，作业格式唯一且仅保证自家系统可读。",
        "machine control",
        ("machine control",),
    ),
    Evidence(
        "G23-CRYSTAL-ENGRAVING-CODE", "一手", "https://raw.githubusercontent.com/Valkqs/CrystalEngraving/main/image_preprocess.py",
        "开源实现把 0-255 灰度直接压成布尔掩膜，密度是常数而非灰度函数。",
        "mask = work <= t if inv else work >= t",
        ("mask",),
    ),
    Evidence(
        "G24-PANO2POINTS", "一手", "https://github.com/yz3440/pano2points",
        "开源链路为 灰度→二值→PLY，点云无单位也无灰度通道。",
        "Point cloud files are unitless",
        ("unitless",),
    ),
    Evidence(
        "G25-CSDN-LAYERS", "二手", "https://blog.csdn.net/weixin_29189987/article/details/166173115",
        "中文规程整理稿：层数/层距共同决定亮度；超范围需分块并靠模糊带过渡。原文未见，标二手。",
        "层数越多越亮",
    ),
    Evidence(
        "G26-REDDIT-SPLIT-OBJ", "一手", "https://www.reddit.com/r/xToolOfficial/comments/1uf6lz9/",
        "分级亮度的可操作手段是把模型拆成多个 obj 分别设功率与点距。",
        "seperated into two different obj files, and that lets you do different setting for each one",
        manual=True,
    ),
)


def static_checks() -> None:
    ids = [item.ident for item in EVIDENCE]
    assert len(ids) == len(set(ids)), "证据编号重复"
    for item in EVIDENCE:
        assert item.grade in {"一手", "二手"}
        assert item.url.startswith(("https://", "http://"))
        assert item.claim.strip() and item.quote.strip()
        if item.grade == "一手" and not item.manual:
            assert item.tokens, f"{item.ident} 缺在线复核关键词"


def online_checks() -> int:
    failures = 0
    for item in EVIDENCE:
        if not item.tokens:
            print(f"SKIP {item.ident}: 二手证据或需人工归档核对，未做自动网页复核")
            continue
        try:
            request = Request(item.url, headers={"User-Agent": "Mozilla/5.0 snowglass-gray-check"})
            with urlopen(request, timeout=20) as response:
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
