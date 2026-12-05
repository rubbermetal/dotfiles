# usb-automount

Mounts filesystems on USB drives, including drives in a USB dock, under `/media` when they are plugged in.
Drives already plugged in at boot are mounted too.

- Each partition gets its own folder: `/media/<label>`, or `/media/<model>` when there is no label
  (`/media/ST500DM002-1BD142`), with `-2`, `-3` ... when the name is taken.
- NTFS (kernel `ntfs3`), FAT, ext4 and btrfs; read-write, owned by uid/gid 1000. NTFS that will not mount
  read-write (Windows hibernated, or a dirty volume) is mounted read-only instead.
- When a drive goes away, or at shutdown, only that drive's mount and folder are removed. Nothing else in
  `/media` is touched.

## Usage

```sh
sudo ./install.sh                              # install or update
sudo ./install.sh --uninstall                  # remove
sudo umount /media/ST500DM002-1BD142           # before unplugging a drive
journalctl -u 'usb-automount@*'                # what was mounted where
sudo /usr/local/sbin/usb-automount add sdd1    # mount one partition by hand
```

## Files

| File | Installed as |
|------|--------------|
| `99-usb-automount.rules` | `/etc/udev/rules.d/`: matches the USB storage driver (`usb-storage`/`uas`), because docks report the drive's own bus (`ata`) |
| `usb-automount@.service` | `/etc/systemd/system/`: one instance per partition, bound to the device, so it stops when the drive is removed |
| `usb-automount` | `/usr/local/sbin/`: does the mount/unmount; records each mount in `/run/usb-automount/` |
