# ACE to PNG to DDS Conversion Tools

These tools help convert Microsoft Train Simulator / Open Rails ACE texture files to PNG files, and then convert edited PNG files to DDS files.

Most users should use the EXE files from the DIST folder. You do not need Python unless you want to run or change the source scripts.

## What you need

### If you are using the EXE files

You need:

1. Windows
2. ImageMagick

You do not need Python.

### Install ImageMagick

1. Download the Windows installer:

   https://imagemagick.org/script/download.php#windows

2. Run the installer.

3. When the installer shows extra options, turn on this option:

   Add application directory to your system path

4. Finish the install.

5. Close and reopen your Command Prompt or terminal window.

6. Check that ImageMagick is installed:

   magick -version

If Windows says magick is not recognized, reinstall ImageMagick and make sure the PATH option above is selected.

## Basic use

Put ace2png.exe and png2dds.exe somewhere easy to find, such as the same folder as your texture files or a tools folder like C:\PROGRAMS.

### Convert ACE files to PNG

Convert one ACE file:

   ace2png.exe texture.ace

Convert all ACE files in a folder:

   ace2png.exe ace_folder -o png_folder

### Convert PNG files to DDS

Convert one PNG file:

   png2dds.exe texture.png

Convert all PNG files in a folder:

   png2dds.exe png_folder --destination dds_folder

Convert all PNG files in a folder and its subfolders:

   png2dds.exe png_folder --destination dds_folder --recursive

## Notes

- Existing PNG or DDS files are not simply overwritten. The old file is kept as a backup with .bak added to the name.
- png2dds.exe automatically uses DXT1 for images without transparency and DXT5 for images with transparency.
- The old png2dds.ps1 file is no longer needed. PNG to DDS conversion is now handled by png2dds.exe / png2dds.py.

## For developers

To run the source scripts directly, install Python 3 and Pillow:

   pip install Pillow

png2dds.py also needs ImageMagick installed.

To build both EXE files and create Ace2DDS.zip:

   python build_release.py

The release ZIP is created from the DIST folder.

Pete Willard, Nov. 2025
