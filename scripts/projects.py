# /// script
# requires-python = ">=3.12"
# dependencies = ["numpy>=2,<3", "gguf==0.19.0"]
# ///
"""工程（`xxx.snowglass/`）的创建、打开、保存与来源校验。

设计口径见 docs/project_format.md 与 docs/decisions.md D15：
  - 工程是目录，不是单文件；识别靠 project.json 的 kind，不靠后缀。
  - 工具本体（bundle）里不放工程数据；工程数据全部在 projects/<名字>.snowglass/。
  - 保存只写 project.json（几十 KB），不重写块云。
  - sources 存相对工程根的路径 + size + mtime_ns，找不到时按 search_roots 回退。
"""

from __future__ import annotations

import json
import os
import re
import shutil
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = ROOT / "projects"
MODELS = ROOT / "data" / "gguf"
EXPORTS = ROOT / "out" / "exports"
KIND = "snowglass.project.v1"
SUFFIX = ".snowglass"

# 盘：一块毛坯。与 decisions.md 默认值表一致，不是新参数。
STOCK_MM = [25, 25, 80]
CARVABLE_MM = [20, 20, 75]
MARGIN_MM = 2.5


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def safe_name(text: str) -> str:
    name = re.sub(r"[^\w.\-]+", "_", (text or "").strip(), flags=re.UNICODE).strip("._")
    if name.upper().split('.')[0] in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1,10)), *(f'LPT{i}' for i in range(1,10))}:
        name = 'project-' + name
    return name[:60] or "未命名"


def relative(path: Path, base: Path) -> tuple[str, str]:
    """存相对**工程根**的路径。跨盘符无法相对时退化为绝对路径并如实标注。"""
    path, base = Path(path).resolve(), Path(base).resolve()
    try:
        return os.path.relpath(path, base).replace("\\", "/"), "project_relative"
    except ValueError:
        return path.as_posix(), "absolute"


def source_identity(path: Path, base: Path) -> dict:
    path = Path(path).resolve()
    value, kind = relative(path, base)
    if path.is_dir():
        # 目录源（safetensors 模型）：没有单一 size，用文件数 + 总字节 + 最新 mtime 当指纹
        files = [p for p in path.rglob("*") if p.is_file()]
        total = sum(p.stat().st_size for p in files)
        newest = max((p.stat().st_mtime_ns for p in files), default=0)
        return {"path": value, "path_kind": kind, "kind": "directory",
                "files": len(files), "size": total, "mtime_ns": newest}
    st = path.stat()
    return {"path": value, "path_kind": kind, "kind": "file",
            "size": st.st_size, "mtime_ns": st.st_mtime_ns}


def locate(entry: dict, base: Path, search_roots: list[str]) -> Path | None:
    """按 entries 的路径与 search_roots 找一个真实存在的文件；找不到返回 None。"""
    if not entry:
        return None
    raw = entry.get("path") or ""
    candidates = []
    if Path(raw).is_absolute():
        candidates.append(Path(raw))
    else:
        # 首选相对工程根；不以 .. 开头时再兼容“相对项目根”的旧写法。
        candidates.append(Path(base) / raw)
        if not raw.startswith(".."):
            candidates.append(ROOT / raw)
    for root in search_roots or []:
        candidates.append(ROOT / root / Path(raw).name)
    for candidate in candidates:
        try:
            # 源可以是 GGUF 单文件，也可以是 safetensors 模型目录
            if candidate.is_file() or candidate.is_dir():
                return candidate.resolve()
        except OSError:
            continue
    return None


def refresh_sources(project: Project) -> dict:
    """老工程可能存的是相对项目根的路径；重新按相对工程根写一遍。"""
    roots = project.doc.get("search_roots") or []
    changed = 0
    for model in project.doc.get("models") or []:
        for role, entry in list((model.get("sources") or {}).items()):
            found = locate(entry, project.dir, roots)
            if found is None:
                continue
            fresh = {**entry, **source_identity(found, project.dir)}
            if fresh != entry:
                model["sources"][role] = fresh
                changed += 1
    project.save()
    return {"changed": changed}


class Project:
    def __init__(self, directory: Path):
        self.dir = Path(directory).resolve()
        self.doc: dict = {}

    # ---- 读 ----
    @property
    def name(self) -> str:
        return self.dir.name[: -len(SUFFIX)] if self.dir.name.endswith(SUFFIX) else self.dir.name

    @property
    def file(self) -> Path:
        return self.dir / "project.json"

    def load(self) -> dict:
        self.doc = json.loads(self.file.read_text(encoding="utf-8"))
        if self.doc.get("kind") != KIND:
            raise ValueError(f"不是 snowglass 工程：{self.file}")
        return self.doc

    # ---- 写 ----
    def save(self, document: dict | None = None, extra: dict | None = None) -> dict:
        if document is not None:
            self.doc["document"] = document
        if extra:
            self.doc.update(extra)
        self.doc["kind"] = KIND
        self.doc["name"] = self.doc.get("name") or self.name
        self.doc["modified_at"] = now()
        self.dir.mkdir(parents=True, exist_ok=True)
        staging = self.dir / ".project.json.tmp"
        staging.write_text(json.dumps(self.doc, ensure_ascii=False, indent=1), encoding="utf-8")
        os.replace(staging, self.file)  # 原子替换，避免写一半被读到
        return {"name": self.name, "dir": str(self.dir), "modified_at": self.doc["modified_at"]}

    # ---- 资源 ----
    def path_of(self, name: str) -> Path:
        return self.dir / name

    def ready(self) -> dict:
        """哪些文件已存在，供前端决定能不能打开。"""
        return {
            "topology": self.path_of("topology.json").is_file(),
            "manifest": self.path_of("manifest.json").is_file(),
            "provenance": self.path_of("provenance.json").is_file(),
            "tensors": len(list((self.dir / "tensors").glob("*.json"))) if (self.dir / "tensors").is_dir() else 0,
        }

    def missing_sources(self) -> list[dict]:
        """返回找不到的源文件，带试过的路径，供界面明确报错而不是猜。"""
        roots = self.doc.get("search_roots") or []
        missing = []
        for model in self.doc.get("models") or []:
            for role, entry in (model.get("sources") or {}).items():
                if locate(entry, self.dir, roots) is None:
                    missing.append({"model": model.get("id"), "role": role,
                                    "path": entry.get("path"), "tried": [entry.get("path"), *roots]})
        return missing


def export_dir(project: Project, ident: str, root: Path | None = None) -> Path:
    """交付物在工程外的独立输出区；任务号与工程名都不能成为路径注入。"""
    if not re.fullmatch(r"task-[0-9]{8}-[0-9]{6}-[a-f0-9]{8}", ident):
        raise ValueError("导出任务号无效")
    name = project.name.removesuffix(SUFFIX)
    return (Path(root) if root is not None else EXPORTS) / safe_name(name) / ident


# ---- 工程的三种入口 ----

def empty_document(name: str) -> dict:
    return {"kind": "snowglass.ux-document.v1", "nodes": [], "view": {}}


def _tray(index: int, model_ids: list[str]) -> dict:
    return {
        "id": f"tray-{index}",
        "name": f"盘 {index}",
        "stock_mm": list(STOCK_MM),
        "carvable_mm": list(CARVABLE_MM),
        "safe_margin_mm": MARGIN_MM,
        "models": model_ids,
        "slice": {"level1": "none", "level2": "none"},
    }


def open_project(name_or_path: str) -> Project:
    raw = Path(name_or_path)
    directory = raw if raw.is_absolute() or raw.exists() else PROJECTS / (safe_name(name_or_path) + SUFFIX)
    if not directory.is_dir():
        raise FileNotFoundError(f"工程不存在：{directory}")
    project = Project(directory)
    project.load()
    return project


def list_projects() -> list[dict]:
    found = []
    if PROJECTS.is_dir():
        for entry in sorted(PROJECTS.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True):
            if not entry.is_dir() or not entry.name.endswith(SUFFIX):
                continue
            item = {"name": entry.name[: -len(SUFFIX)], "dir": str(entry)}
            try:
                doc = json.loads((entry / "project.json").read_text(encoding="utf-8"))
                item["models"] = [m.get("name") for m in doc.get("models") or []]
                item["modified_at"] = doc.get("modified_at")
                item["kind"] = doc.get("kind")
            except (OSError, ValueError):
                item["kind"] = None
            found.append(item)
    return found


LAST = ROOT / "cache" / "last_project.txt"


def remember(project: "Project") -> None:
    """记住最后一次打开的工程。重启后按它恢复，而不是按修改时间猜。"""
    try:
        LAST.parent.mkdir(parents=True, exist_ok=True)
        LAST.write_text(project.name, encoding="utf-8")
    except OSError:
        pass


def last_name() -> str | None:
    try:
        return LAST.read_text(encoding="utf-8").strip() or None
    except OSError:
        return None


def list_models() -> list[dict]:
    """本地文件集列表；HF 下载只有完成标记的目录会被列出。"""
    import model_package as package
    found = []
    if MODELS.is_dir():
        for entry in sorted(MODELS.rglob('*.gguf')):
            stat = entry.stat()
            found.append({'name': entry.name, 'path': str(entry), 'size': stat.st_size,
                          'format': 'gguf', 'mtime_ns': stat.st_mtime_ns})
    root = ROOT / 'data/models'
    if root.is_dir():
        for folder in sorted(root.iterdir()):
            if not folder.is_dir():
                continue
            # 有固定 commit/job 层的目录由完成标记盘点，不把未完成 shards 单列。
            names = [p.name for p in folder.iterdir() if p.is_file()]
            for option in package.candidates(names, lambda n: package.read_json(folder / n)):
                found.append({'name': folder.name + ' / ' + option['id'], 'path': str(folder / option['id']),
                              'size': sum((folder / f).stat().st_size for f in option['files'] if (folder / f).is_file()),
                              'format': option['format']})
        for marker in sorted(root.rglob('model-package.json')):
            try:
                record = package.read_json(marker)
                src = record['source']
                found.append({'name': record['origin']['repo'] + ' @ ' + record['origin']['commit'][:8],
                              'path': str(marker.parent / src['selection']), 'format': 'model-package',
                              'size': sum(f['bytes'] for f in record['origin']['files']), 'package': record})
            except (OSError, ValueError, KeyError, TypeError):
                continue
    return found


def save_as(project: Project, name: str, document: dict | None, copy_blocks: bool = True) -> Project:
    """复制工程到新目录。

    默认连块云一起复制：验收要求“改其中一份不影响另一份”，
    只复制 project.json 会让副本依赖原工程，改名或删除原工程就断。
    """
    directory = PROJECTS / (safe_name(name) + SUFFIX)
    if directory.exists():
        raise FileExistsError(f"同名工程已存在：{directory.name}")
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "export").mkdir()
    if copy_blocks:
        for item in ("topology.json", "manifest.json", "provenance.json", "import-report.json"):
            source = project.dir / item
            if source.is_file():
                shutil.copy2(source, directory / item)
        source_tensors = project.dir / "tensors"
        if source_tensors.is_dir():
            shutil.copytree(source_tensors, directory / "tensors")
        # 二级缓存也属于工程，另存为必须复制，不能只保留原工程的指针。
        source_blocks = project.dir / "blocks"
        if source_blocks.is_dir():
            shutil.copytree(source_blocks, directory / "blocks", ignore=shutil.ignore_patterns('*.part', '*.tmp'))
    copy = Project(directory)
    copy.doc = json.loads(json.dumps(project.doc))
    copy.doc["name"] = copy.name
    copy.doc["created_at"] = now()
    copy.doc.pop('exports', None)  # 交付物没有复制，副本不引用原工程导出目录。
    copy.save(document if document is not None else copy.doc.get("document"))
    return copy


def status(project: Project | None) -> dict:
    if project is None:
        return {"open": False, "projects": list_projects(), "models": list_models()}
    return {"open": True, "name": project.name, "dir": str(project.dir),
            "files": {"topology": "/p/topology.json", "manifest": "/p/manifest.json",
                      "provenance": "/p/provenance.json", "tensor_dir": "/p/tensors/"},
            "ready": project.ready(), "missing_sources": project.missing_sources(),
            "document": project.doc.get("document"),
            "exports": project.doc.get("exports") or [], "secondary_runs": project.doc.get("secondary_runs") or [],
            "trays": project.doc.get("trays") or [], "import": project.doc.get('import'), "models": list_models(),
            "projects": list_projects()}


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="工程维护：列出与显式刷新来源；创建走模型导入检查")
    parser.add_argument("--list", action="store_true", help="列出已有工程与本地模型")
    parser.add_argument("--refresh-sources", help="重写某个工程的 sources 为相对工程根")
    args = parser.parse_args()

    if args.refresh_sources:
        project = open_project(args.refresh_sources)
        print(refresh_sources(project))
        print(json.dumps([m["sources"] for m in project.doc["models"]], ensure_ascii=False, indent=1))
    elif args.list:
        for item in list_projects():
            print(f"工程  {item['name']}\t{item.get('modified_at') or '-'}\t{item.get('models')}")
        for item in list_models():
            print(f"模型  {item['name']}\t{item['size'] / 1e9:.2f} GB")
    else:
        parser.print_help()
