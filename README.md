# diskmount

Zero-dependency Python 3 CLI tool to search available local disks on Linux and interactively mount or unmount them.

Uses `lsblk` for discovery and `udisksctl` for rootless mounting (falls back to `sudo mount`/`umount` when `udisksctl` is not available).

## Requirements

- Linux
- Python 3.8+
- `lsblk` (`util-linux`)
- `udisksctl` (`udisks2`, recommended for rootless mounts)

## Usage

Run interactively:

```bash
./diskmount.py
```

Inside the interactive prompt:
- Enter a number (`1`, `2`, ...) to mount an unmounted partition or unmount a mounted one
- `/query` or plain text to filter by path, label, model, filesystem, transport (`nvme`, `sata`, `usb`), UUID, or mountpoint
- `c` to clear the search filter
- `a` to toggle showing all partitions (including system, EFI, recovery, and unformatted partitions)
- `u` to toggle showing only unmounted partitions
- `r` to refresh
- `q` to quit

Non-interactive commands:

```bash
# List mountable disks
./diskmount.py --list

# Search for NVMe disks
./diskmount.py --list --search nvme

# Show only unmounted partitions, including EFI/system/recovery
./diskmount.py --list --all --unmounted

# JSON output for scripting
./diskmount.py --json

# Mount or unmount directly by path, name, UUID, label, or unique query
./diskmount.py --mount /dev/nvme0n1p3
./diskmount.py --mount "New Volume" --read-only
./diskmount.py --unmount nvme0n1p3
```

## Optional: install on PATH

```bash
chmod +x diskmount.py
ln -s "$(pwd)/diskmount.py" ~/.local/bin/diskmount
```

## Tests

```bash
python3 -m unittest discover -s tests
```

## License

MIT
