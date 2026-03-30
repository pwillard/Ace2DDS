# ACE → PNG → DDS Conversion Tools

These utilities simplify working with Microsoft Train Simulator (MSTS) and Open Rails legacy `ACE` texture formats.

## Overview

This workflow converts `.ACE` texture files into editable `.PNG` images, allowing you to touch up textures before exporting them as `.DDS` for OpenRails.

This is a work-in-progress, and the tools are not yet fully tested or fully featured. Use at your own risk.

## Requirements

Windows Operating System
Windows Powershell 7.5 or newer.  https://github.com/PowerShell/PowerShell/releases/download/v7.6.0/PowerShell-7.6.0-win-x64.msi
ImageMagick  https://imagemagick.org/archive/binaries/ImageMagick-7.1.2-18-Q16-HDRI-x64-dll.exe
Python 3
After Python, install the PIL Package - `pip install Pillow`


See Documentation for installation and usage instructions.

## Background

The code is written in Python and uses the `PIL` (Python Imaging Library) and `directx` libraries to convert `.ACE` files to `.PNG` .

The `ace2png.exe` tool is a command-line tool that extracts all `.ACE` files from a directory and converts them to `.PNG` format. It preserves alpha transparency and supports both compressed and structured `.ACE` files (DXT1/DXT3/DXT5).

The `png2dds.ps1` tool is a command line tool that converts all of the PNG files in the path to an equivalent DDS file, located in a DDS folder.

This set of scripts no longer uses the Microsoft DirectX `TEXCONV.EXE` tool as it was found to not create the DDS files reliably under these conditions.

The Python programs were converted to Windows executables using the `pyinstaller` utility. This allows them to be run on any Windows system without the need for Python or any other dependencies.

All of the files should be placed somewhere on your system executyble path, like a folder you call C:\PROGRAMS, for example.  An environment variable link should be created to make that path active, if it is not already.


Pete Willard, Nov. 2025