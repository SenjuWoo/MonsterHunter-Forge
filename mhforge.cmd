@echo off
setlocal EnableExtensions DisableDelayedExpansion
rem Monster Hunter Forge launcher: the checkout is the install. Standard library only, no venv.
rem -I -S: isolated. Neither the current folder, PYTHONPATH nor site-packages is on sys.path, so a file named json.py
rem beside the mod you are working on can never run inside the forge. The source folder is handed over in an
rem environment variable: no path is pasted into code, so spaces, ! and ( ) in it are harmless.
set "MHFORGE_ROOT=%~dp0"
python -I -S -c "import os,sys;sys.path.insert(0,os.path.join(os.environ['MHFORGE_ROOT'],'src'));from mhforge.cli import main;sys.exit(main())" %*
exit /b %ERRORLEVEL%
