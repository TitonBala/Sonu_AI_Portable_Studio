# Windows installer (USB)

## What the user does
1. Download `SonuAI-Installer.exe` from the GitHub Actions artifact or Releases.
2. Plug in the USB drive or pendrive (8 GB or more).
3. Open `SonuAI-Installer.exe` and accept the administrator prompt (needed for formatting).
4. Select the drive. Choose exFAT (default) or NTFS.
5. Type `FORMAT X:` exactly as shown, then press **Format and install**.
6. The drive is formatted (ALL DATA ERASED), the app is copied to the drive root, and the folders are created.
7. Copy your `.gguf` model into `Models\GGUF\` on the drive. Run `SonuAI.exe` from the drive.

## Safety rules
- Only removable drives are listed. Fixed disks and the system drive (C:) are never listed or formatted.
- The drive must be at least 8 GB.
- Formatting only happens after the typed confirmation matches the selected letter.
- The drive is re-checked (label and size) just before formatting; if it changed, nothing is formatted.

## Known limitations
- Some USB SSDs report themselves as "fixed" to Windows and will therefore not appear in the list.
  This is deliberate: the installer will not format fixed disks.
- Formatting uses the built-in Windows `format` command. Windows may refuse if another program holds the drive open; close those programs and retry.
- FAT32 is not offered because it cannot store a 5+ GB model file.
- Not yet verified on real Windows hardware in this project. Build and test with `build_windows.bat` and `build_installer.bat` before release.
