# ACE → PNG → DDS Conversion Tools

These utilities simplify working with Microsoft Train Simulator (MSTS) and Open Rails legacy `ACE` texture formats.

## Overview

This workflow converts `.ACE` texture files into editable `.PNG` images, allowing you to touch up textures before exporting them as `.DDS` for OpenRails.

This is a work-in-progress, and the tools are not yet fully tested or fully featured. Use at your own risk.

## Requirements

Windows Operating System
Windows Direct X SDK file `texconv.exe`   

See Documentation for installation and usage instructions.

## Background

The code is written in Python and uses the `PIL` (Python Imaging Library) and `directx` libraries to convert `.ACE` files to `.PNG` and `.DDS` files.

The `ace2png.exe` tool is a command-line tool that extracts all `.ACE` files from a directory and converts them to `.PNG` format. It preserves alpha transparency and supports both compressed and structured `.ACE` files (DXT1/DXT3/DXT5).

The `tex2ddS.exe` tool is a command-line tool that converts `.PNG`, `.BMP`, `.TGA` files to `.DDS` format using Microsoft's `texconv.exe` utility. It calls `texconv.exe` internally to create DDS files, hopefully with mipmaps.

The programs were converted to Windows executables using the `pyinstaller` utility. This allows them to be run on any Windows system without the need for Python or any other dependencies.


Pete Willard, Nov. 2025