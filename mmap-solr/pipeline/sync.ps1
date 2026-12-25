# this script syncs photos, tablet info, from the MMAP "white external drive" D: to
# the AWS EC2 instance.
#
# it uses rclone, which is configured with a remote using appropriate credentials.
#
# it will not run anywhere else without tweaks!

Get-date
echo "Relax, this may take a while. Do not interrupt the process, please."

cd C:\Users\mmap-user

.\Downloads\rclone\rclone.exe sync "D:\2025-2026 photos downloads" AWSjbl:/mnt/images/LaosPhotos/2026_photos_downloads >> aws.log 2>&1
.\Downloads\rclone\rclone.exe sync "D:\site photos" AWSjbl:/mnt/images/LaosPhotos/originals >> aws.log 2>&1
.\Downloads\rclone\rclone.exe sync "D:\GIS Data" AWSjbl:/mnt/images/MMAP_GIS_data >> aws.log 2>&1
.\Downloads\rclone\rclone.exe sync "D:\Tablet Backups" AWSjbl:/mnt/images/LaosPhotos/MMAP_tablet_backups >> aws.log 2>&1

Get-Content *.log | Measure-Object -Line

.\Downloads\rclone\rclone.exe copy aws.log AWSjbl:/mnt/images/LaosPhotos

Get-date
echo "Done!"

