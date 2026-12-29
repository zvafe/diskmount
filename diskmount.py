#!/usr/bin/env python3
"""diskmount - Interactive CLI tool to search and mount local disks on Linux."""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import asdict, dataclass
from typing import Iterable, List, Optional

EXCLUDED_TYPES = {"loop", "rom", "zram", "ram"}
SYSTEM_MOUNTPOINTS = {"/", "/boot", "/boot/efi", "/recovery", "[SWAP]"}
IGNORED_PARTTYPES = {
    "efi system",
    "microsoft reserved",
    "windows recovery environment",
    "linux swap",
    "swap",
}


@dataclass
class DiskEntry:
    name: str
    path: str
    size: str
    fstype: str
    label: str
    partlabel: str
    parttypename: str
    uuid: str
    mountpoints: List[str]
    model: str
    tran: str
    removable: bool
    readonly: bool
    is_system: bool
    is_hidden_default: bool

    @property
    def is_mounted(self) -> bool:
        return bool(self.mountpoints)

    @property
    def mount_display(self) -> str:
        if not self.mountpoints:
            return "(unmounted)"
        return ", ".join(self.mountpoints)

    @property
    def display_label(self) -> str:
        if self.label:
            return self.label
        if self.partlabel and self.partlabel.lower() not in {"basic data partition"}:
            return self.partlabel
        return "-"

    def matches(self, query: str) -> bool:
        q = query.strip().lower()
        if not q:
            return True
        haystack = " ".join(
            [
                self.name,
                self.path,
                self.size,
                self.fstype,
                self.label,
                self.partlabel,
                self.parttypename,
                self.uuid,
                self.model,
                self.tran,
                " ".join(self.mountpoints),
                "removable" if self.removable else "",
                "mounted" if self.is_mounted else "unmounted",
            ]
        ).lower()
        return all(token in haystack for token in q.split())


class Palette:
    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        if not self.enabled:
            return text
        return f"\033[{code}m{text}\033[0m"

    def bold(self, text: str) -> str:
        return self._wrap("1", text)

    def dim(self, text: str) -> str:
        return self._wrap("2", text)

    def green(self, text: str) -> str:
        return self._wrap("32", text)

    def yellow(self, text: str) -> str:
        return self._wrap("33", text)

    def red(self, text: str) -> str:
        return self._wrap("31", text)

    def cyan(self, text: str) -> str:
        return self._wrap("36", text)


def _clean_mountpoints(raw_mountpoints: Optional[Iterable[Optional[str]]]) -> List[str]:
    if not raw_mountpoints:
        return []
    return [mp for mp in raw_mountpoints if mp]


def parse_lsblk_json(data: dict) -> List[DiskEntry]:
    """Flatten lsblk JSON output into a list of mountable DiskEntry items."""
    entries: List[DiskEntry] = []

    def walk(
        node: dict,
        parent_model: str = "",
        parent_tran: str = "",
        parent_rm: bool = False,
    ) -> None:
        dev_type = (node.get("type") or "").lower()
        name = node.get("name") or ""
        if dev_type in EXCLUDED_TYPES or name.startswith(("zram", "loop")):
            return

        model = (node.get("model") or parent_model or "").strip()
        tran = (node.get("tran") or parent_tran or "").strip()
        removable = bool(node.get("rm")) or bool(node.get("hotplug")) or parent_rm
        children = node.get("children") or []

        fstype = (node.get("fstype") or "").strip()
        label = (node.get("label") or "").strip()
        partlabel = (node.get("partlabel") or "").strip()
        parttypename = (node.get("parttypename") or "").strip()
        uuid = (node.get("uuid") or "").strip()
        mountpoints = _clean_mountpoints(node.get("mountpoints"))
        path = node.get("path") or f"/dev/{name}"
        size = (node.get("size") or "").strip()
        readonly = bool(node.get("ro"))

        # Include leaf devices (partitions, or unpartitioned disks with a filesystem).
        include_node = bool(fstype) or (dev_type == "part" and not children)
        if dev_type == "disk" and children and not fstype:
            include_node = False

        if include_node:
            is_system = (
                any(mp in SYSTEM_MOUNTPOINTS for mp in mountpoints)
                or parttypename.lower() in IGNORED_PARTTYPES
                or fstype.lower() == "swap"
                or label.upper() == "RECOVERY"
            )
            is_hidden_default = is_system or not fstype
            entries.append(
                DiskEntry(
                    name=name,
                    path=path,
                    size=size,
                    fstype=fstype or "-",
                    label=label,
                    partlabel=partlabel,
                    parttypename=parttypename,
                    uuid=uuid,
                    mountpoints=mountpoints,
                    model=model or "-",
                    tran=tran or "-",
                    removable=removable,
                    readonly=readonly,
                    is_system=is_system,
                    is_hidden_default=is_hidden_default,
                )
            )

        for child in children:
            walk(child, model, tran, removable)

    for device in data.get("blockdevices", []):
        walk(device)

    return entries


def discover_disks() -> List[DiskEntry]:
    """Run lsblk and return parsed disk entries."""
    if not shutil.which("lsblk"):
        raise RuntimeError("lsblk is not installed or not in PATH.")

    columns = [
        "NAME",
        "PATH",
        "SIZE",
        "TYPE",
        "FSTYPE",
        "LABEL",
        "PARTLABEL",
        "PARTTYPENAME",
        "UUID",
        "MOUNTPOINTS",
        "MODEL",
        "TRAN",
        "RM",
        "RO",
        "HOTPLUG",
    ]
    cmd = ["lsblk", "-J", "-o", ",".join(columns)]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode != 0:
        raise RuntimeError(f"lsblk failed: {result.stderr.strip() or result.stdout.strip()}")

    data = json.loads(result.stdout)
    return parse_lsblk_json(data)


def filter_disks(
    disks: List[DiskEntry],
    query: str = "",
    show_all: bool = False,
    unmounted_only: bool = False,
) -> List[DiskEntry]:
    filtered: List[DiskEntry] = []
    for disk in disks:
        if not show_all and disk.is_hidden_default:
            continue
        if unmounted_only and disk.is_mounted:
            continue
        if not disk.matches(query):
            continue
        filtered.append(disk)
    return filtered


def _extract_mountpoint(output: str) -> Optional[str]:
    match = re.search(r"\bat\s+(.+?)\.?$", output.strip())
    return match.group(1).strip() if match else None


def mount_disk(disk: DiskEntry, read_only: bool = False) -> tuple[bool, str]:
    if disk.is_mounted:
        return True, f"{disk.path} is already mounted at {disk.mount_display}"

    if disk.fstype == "-":
        return False, f"{disk.path} has no detected filesystem."

    if shutil.which("udisksctl"):
        cmd = ["udisksctl", "mount", "-b", disk.path]
        if read_only:
            cmd.extend(["-o", "ro"])
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        output = (result.stdout + "\n" + result.stderr).strip()
        if result.returncode == 0:
            mp = _extract_mountpoint(result.stdout)
            if mp:
                return True, f"Mounted {disk.path} at {mp}"
            return True, output or f"Mounted {disk.path}"
        return False, output or f"Failed to mount {disk.path}"

    # Fallback when udisksctl is unavailable
    target_name = disk.label or disk.uuid or disk.name
    safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", target_name)
    mount_dir = os.path.join("/mnt", safe_name)
    opts = ["-o", "ro"] if read_only else []
    cmd = ["sudo", "mkdir", "-p", mount_dir]
    subprocess.run(cmd, check=False)
    mount_cmd = ["sudo", "mount", *opts, disk.path, mount_dir]
    result = subprocess.run(mount_cmd, capture_output=True, text=True, check=False)
    if result.returncode == 0:
        return True, f"Mounted {disk.path} at {mount_dir}"
    return False, (result.stderr or result.stdout).strip() or f"Failed to mount {disk.path}"


def unmount_disk(disk: DiskEntry) -> tuple[bool, str]:
    if not disk.is_mounted:
        return True, f"{disk.path} is not mounted."

    if shutil.which("udisksctl"):
        cmd = ["udisksctl", "unmount", "-b", disk.path]
        result = subprocess.run(cmd, capture_output=True, text=True, check=False)
        output = (result.stdout + "\n" + result.stderr).strip()
        if result.returncode == 0:
            return True, output or f"Unmounted {disk.path}"
        return False, output or f"Failed to unmount {disk.path}"

    cmd = ["sudo", "umount", disk.path]
    result = subprocess.run(cmd, capture_output=True, text=True, check=False)
    if result.returncode == 0:
        return True, f"Unmounted {disk.path}"
    return False, (result.stderr or result.stdout).strip() or f"Failed to unmount {disk.path}"


def resolve_disk(disks: List[DiskEntry], selector: str) -> tuple[Optional[DiskEntry], str]:
    """Find a single disk by exact path/name/UUID/label or unique substring."""
    s = selector.strip()
    s_lower = s.lower()

    for attr in ("path", "name", "uuid", "label"):
        exact = [d for d in disks if getattr(d, attr).lower() == s_lower and getattr(d, attr)]
        if len(exact) == 1:
            return exact[0], ""
        if len(exact) > 1:
            names = ", ".join(d.path for d in exact)
            return None, f"Multiple disks match '{selector}': {names}"

    matches = [d for d in disks if d.matches(s)]
    if len(matches) == 1:
        return matches[0], ""
    if not matches:
        return None, f"No disk matched '{selector}'."
    names = ", ".join(d.path for d in matches)
    return None, f"Multiple disks match '{selector}': {names}"


def render_table(
    disks: List[DiskEntry],
    pal: Palette,
    query: str = "",
    show_all: bool = False,
) -> str:
    header_parts = ["Local Disks"]
    flags = []
    if show_all:
        flags.append("all")
    if query:
        flags.append(f"filter: {query!r}")
    if flags:
        header_parts.append(f"({', '.join(flags)})")

    lines = [pal.bold(" ".join(header_parts))]

    if not disks:
        lines.append(pal.dim("  No matching disks found."))
        return "\n".join(lines)

    headers = ["#", "DEVICE", "SIZE", "FS", "LABEL", "TRAN", "MODEL", "STATUS / MOUNTPOINT"]
    rows = []
    for idx, d in enumerate(disks, start=1):
        model_display = d.model if len(d.model) <= 24 else d.model[:21] + "..."
        label_display = d.display_label
        if len(label_display) > 18:
            label_display = label_display[:15] + "..."
        rows.append(
            [
                str(idx),
                d.path,
                d.size,
                d.fstype,
                label_display,
                d.tran,
                model_display,
                d.mount_display,
            ]
        )

    widths = [len(h) for h in headers]
    for row in rows:
        for i, cell in enumerate(row):
            widths[i] = max(widths[i], len(cell))

    header_line = "  ".join(h.ljust(widths[i]) for i, h in enumerate(headers))
    lines.append(pal.dim(header_line))
    lines.append(pal.dim("-" * len(header_line)))

    for disk, row in zip(disks, rows):
        cells = [cell.ljust(widths[i]) for i, cell in enumerate(row)]
        # Color status column and index
        cells[0] = pal.cyan(cells[0])
        if disk.is_mounted:
            cells[-1] = pal.green(cells[-1])
        elif disk.is_system:
            cells[-1] = pal.dim(cells[-1])
        else:
            cells[-1] = pal.yellow(cells[-1])
        lines.append("  ".join(cells))

    return "\n".join(lines)


def interactive_loop(
    query: str,
    show_all: bool,
    unmounted_only: bool,
    read_only: bool,
    pal: Palette,
) -> int:
    while True:
        try:
            all_disks = discover_disks()
        except Exception as exc:
            print(pal.red(f"Error: {exc}"), file=sys.stderr)
            return 1

        visible = filter_disks(all_disks, query=query, show_all=show_all, unmounted_only=unmounted_only)
        print()
        print(render_table(visible, pal, query=query, show_all=show_all))
        print()
        print(
            pal.dim(
                "Enter # to mount/unmount | /text search | c clear filter | "
                "a toggle all | u toggle unmounted | r refresh | q quit"
            )
        )

        try:
            choice = input(pal.bold("diskmount> ")).strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0

        if not choice or choice.lower() in {"q", "quit", "exit"}:
            return 0

        if choice.lower() == "r":
            continue
        if choice.lower() == "a":
            show_all = not show_all
            continue
        if choice.lower() == "u":
            unmounted_only = not unmounted_only
            continue
        if choice.lower() == "c":
            query = ""
            continue
        if choice.startswith("/"):
            query = choice[1:].strip()
            continue

        selected: Optional[DiskEntry] = None
        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(visible):
                selected = visible[idx - 1]
            else:
                print(pal.red(f"Invalid selection: {idx} (choose 1-{len(visible)})"))
                continue
        else:
            # Allow typing a search term directly to filter
            query = choice
            continue

        if selected.is_system and selected.is_mounted:
            print(pal.red(f"Refusing to unmount system partition {selected.path} ({selected.mount_display})."))
            continue

        if selected.is_mounted:
            ok, msg = unmount_disk(selected)
        else:
            ok, msg = mount_disk(selected, read_only=read_only)

        print(pal.green(msg) if ok else pal.red(msg))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="diskmount",
        description="Search available local disks and mount or unmount them interactively.",
    )
    parser.add_argument(
        "-s", "--search",
        default="",
        help="Filter disks by path, label, model, filesystem, transport, UUID, or mountpoint.",
    )
    parser.add_argument(
        "-a", "--all",
        action="store_true",
        help="Include system, EFI, recovery, and unformatted partitions.",
    )
    parser.add_argument(
        "-u", "--unmounted",
        action="store_true",
        help="Show only unmounted partitions.",
    )
    parser.add_argument(
        "-l", "--list",
        action="store_true",
        help="List matching disks and exit (non-interactive).",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        help="Output matching disks as JSON and exit.",
    )
    parser.add_argument(
        "-m", "--mount",
        metavar="TARGET",
        help="Mount a disk by device path, name, UUID, label, or unique search term.",
    )
    parser.add_argument(
        "-U", "--unmount",
        metavar="TARGET",
        help="Unmount a disk by device path, name, UUID, label, or unique search term.",
    )
    parser.add_argument(
        "-r", "--read-only",
        action="store_true",
        help="Mount read-only.",
    )
    parser.add_argument(
        "--no-color",
        action="store_true",
        help="Disable colored output.",
    )
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    use_color = sys.stdout.isatty() and not args.no_color and "NO_COLOR" not in os.environ
    pal = Palette(use_color)

    if args.mount and args.unmount:
        print(pal.red("Error: choose either --mount or --unmount, not both."), file=sys.stderr)
        return 2

    if args.mount or args.unmount:
        try:
            all_disks = discover_disks()
        except Exception as exc:
            print(pal.red(f"Error: {exc}"), file=sys.stderr)
            return 1

        target = args.mount or args.unmount
        pool = all_disks if args.all else filter_disks(all_disks, show_all=True)
        disk, err = resolve_disk(pool, target)
        if not disk:
            print(pal.red(f"Error: {err}"), file=sys.stderr)
            return 1

        if args.mount:
            ok, msg = mount_disk(disk, read_only=args.read_only)
        else:
            if disk.is_system and disk.is_mounted:
                print(
                    pal.red(f"Error: refusing to unmount system partition {disk.path} ({disk.mount_display})."),
                    file=sys.stderr,
                )
                return 1
            ok, msg = unmount_disk(disk)

        print(pal.green(msg) if ok else pal.red(msg), file=sys.stdout if ok else sys.stderr)
        return 0 if ok else 1

    if args.list or args.json:
        try:
            all_disks = discover_disks()
        except Exception as exc:
            print(pal.red(f"Error: {exc}"), file=sys.stderr)
            return 1

        visible = filter_disks(
            all_disks,
            query=args.search,
            show_all=args.all,
            unmounted_only=args.unmounted,
        )
        if args.json:
            payload = [
                {
                    **asdict(d),
                    "is_mounted": d.is_mounted,
                }
                for d in visible
            ]
            print(json.dumps(payload, indent=2))
        else:
            print(render_table(visible, pal, query=args.search, show_all=args.all))
        return 0

    return interactive_loop(
        query=args.search,
        show_all=args.all,
        unmounted_only=args.unmounted,
        read_only=args.read_only,
        pal=pal,
    )


if __name__ == "__main__":
    raise SystemExit(main())
