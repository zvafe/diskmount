import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import diskmount


SAMPLE_LSBLK = {
    "blockdevices": [
        {
            "name": "sda",
            "path": "/dev/sda",
            "size": "931.5G",
            "type": "disk",
            "fstype": None,
            "label": None,
            "partlabel": None,
            "parttypename": None,
            "uuid": None,
            "mountpoints": [None],
            "model": "HGST HTS721010A9E630",
            "tran": "sata",
            "rm": False,
            "ro": False,
            "hotplug": False,
            "children": [
                {
                    "name": "sda1",
                    "path": "/dev/sda1",
                    "size": "931.5G",
                    "type": "part",
                    "fstype": "ntfs",
                    "label": "New Volume",
                    "partlabel": None,
                    "parttypename": "HPFS/NTFS/exFAT",
                    "uuid": "309CCF3D9CCEFC7A",
                    "mountpoints": [None],
                    "model": None,
                    "tran": None,
                    "rm": False,
                    "ro": False,
                    "hotplug": False,
                }
            ],
        },
        {
            "name": "nvme0n1",
            "path": "/dev/nvme0n1",
            "size": "476.9G",
            "type": "disk",
            "fstype": None,
            "label": None,
            "partlabel": None,
            "parttypename": None,
            "uuid": None,
            "mountpoints": [None],
            "model": "XPG GAMMIX S11 Pro",
            "tran": "nvme",
            "rm": False,
            "ro": False,
            "hotplug": False,
            "children": [
                {
                    "name": "nvme0n1p1",
                    "path": "/dev/nvme0n1p1",
                    "size": "100M",
                    "type": "part",
                    "fstype": "vfat",
                    "label": None,
                    "partlabel": "EFI system partition",
                    "parttypename": "EFI System",
                    "uuid": "EC59-22BC",
                    "mountpoints": [None],
                    "model": None,
                    "tran": "nvme",
                    "rm": False,
                    "ro": False,
                    "hotplug": False,
                },
                {
                    "name": "nvme0n1p2",
                    "path": "/dev/nvme0n1p2",
                    "size": "16M",
                    "type": "part",
                    "fstype": None,
                    "label": None,
                    "partlabel": "Microsoft reserved partition",
                    "parttypename": "Microsoft reserved",
                    "uuid": None,
                    "mountpoints": [None],
                    "model": None,
                    "tran": "nvme",
                    "rm": False,
                    "ro": False,
                    "hotplug": False,
                },
                {
                    "name": "nvme0n1p3",
                    "path": "/dev/nvme0n1p3",
                    "size": "475.9G",
                    "type": "part",
                    "fstype": "ntfs",
                    "label": None,
                    "partlabel": "Basic data partition",
                    "parttypename": "Microsoft basic data",
                    "uuid": "A2CA5E84CA5E551F",
                    "mountpoints": ["/media/andy/A2CA5E84CA5E551F"],
                    "model": None,
                    "tran": "nvme",
                    "rm": False,
                    "ro": False,
                    "hotplug": False,
                },
            ],
        },
        {
            "name": "zram0",
            "path": "/dev/zram0",
            "size": "16G",
            "type": "disk",
            "fstype": None,
            "mountpoints": ["[SWAP]"],
        },
    ]
}


class DiskmountTests(unittest.TestCase):
    def setUp(self):
        self.disks = diskmount.parse_lsblk_json(SAMPLE_LSBLK)

    def test_parse_excludes_zram_and_inherits_model(self):
        paths = [d.path for d in self.disks]
        self.assertNotIn("/dev/zram0", paths)
        sda1 = next(d for d in self.disks if d.path == "/dev/sda1")
        self.assertEqual(sda1.model, "HGST HTS721010A9E630")
        self.assertEqual(sda1.tran, "sata")

    def test_default_filter_hides_system_and_unformatted(self):
        visible = diskmount.filter_disks(self.disks, show_all=False)
        self.assertEqual([d.path for d in visible], ["/dev/sda1", "/dev/nvme0n1p3"])

    def test_search_filter(self):
        nvme = diskmount.filter_disks(self.disks, query="nvme")
        self.assertEqual([d.path for d in nvme], ["/dev/nvme0n1p3"])

    def test_unmounted_filter(self):
        unmounted = diskmount.filter_disks(self.disks, unmounted_only=True)
        self.assertEqual([d.path for d in unmounted], ["/dev/sda1"])

    def test_resolve_disk(self):
        disk, err = diskmount.resolve_disk(self.disks, "nvme0n1p3")
        self.assertEqual(err, "")
        self.assertIsNotNone(disk)
        self.assertEqual(disk.path, "/dev/nvme0n1p3")

        disk, err = diskmount.resolve_disk(self.disks, "New Volume")
        self.assertEqual(err, "")
        self.assertEqual(disk.path, "/dev/sda1")

    def test_extract_mountpoint(self):
        self.assertEqual(
            diskmount._extract_mountpoint("Mounted /dev/nvme0n1p3 at /media/andy/A2CA5E84CA5E551F\n"),
            "/media/andy/A2CA5E84CA5E551F",
        )


if __name__ == "__main__":
    unittest.main()
