SYNCING THE WEH TO THE SERVER

At the top of the drive:
  preview_sync.cmd   double-click first: lists what would change, changes nothing
  sync_to_aws.cmd    double-click to sync

SETTING UP (once): on the computer that has been syncing, with the drive plugged
in, double-click setup_sync.cmd in the drive-sync folder. It puts everything
below onto the drive and tests the connection. By hand instead:

This folder (sync\) must also hold the three files below. They are not in git,
because the last two give access to the server.

  rclone.exe    from C:\Users\mmap-user\Downloads\rclone\ on the old computer
  rclone.conf   to find it, run:  rclone.exe config file
                Keep only the [AWSjbl] section in the copy on the drive.
  key.pem       the file named on the key_file line of rclone.conf, renamed
                key.pem. (No key_file line: no key.pem needed.)

Anyone holding the drive can use these to get into the server. Use a key that is
only for syncing, so that it can be removed from the server if the drive is lost.
