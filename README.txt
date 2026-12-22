PIXELS - Windows build package
==============================

This package contains the Python source and an automated Windows build workflow.

Build locally on Windows 10/11:
1. Install Python 3.13 from python.org and enable the Python launcher (py).
2. Open PowerShell in this folder.
3. Run: powershell -ExecutionPolicy Bypass -File .\build_windows.ps1
4. The app will be in dist\PIXELS\PIXELS.exe. Keep the entire PIXELS folder.

Build on GitHub Actions:
1. Create a GitHub repository and upload the contents of this folder to it.
2. Open the repository's Actions tab.
3. Select "Build PIXELS for Windows" and choose "Run workflow" (or push to main/master).
4. Open the completed workflow run and download the PIXELS-Windows-x64 artifact.
5. Extract it. PIXELS.exe is inside the PIXELS folder.

The build is unsigned. It may still receive an unknown-publisher or SmartScreen
warning. This package does not attempt to bypass security software. Do not
disable Microsoft Defender to run it.

PIXELS uses pynput to listen for keyboard/mouse input and send repeated key
presses chosen by the user. It does not include a network client or downloader.
See PIXELS.py for the source.
