import os
import sys

if __name__ == "__main__":
    if getattr(sys, "frozen", False):
        # Packaged app: PyInstaller's matplotlib hook points MPLCONFIGDIR at a throwaway temp folder, so the
        # font cache would be rebuilt on every start and every panel render. Keep it with the app's data instead.
        from figstudio.paths import data_root
        os.environ["MPLCONFIGDIR"] = str(data_root() / "matplotlib")
    if getattr(sys, "frozen", False):
        # Safety net for exFAT drives: hidden "._*.mplstyle" files make matplotlib crash on import.
        from pathlib import Path
        stylelib = Path(getattr(sys, "_MEIPASS", "")) / "matplotlib" / "mpl-data" / "stylelib"
        for junk in stylelib.glob("._*"):
            try:
                junk.unlink()
            except OSError:
                pass
    if len(sys.argv) > 2 and sys.argv[1] == "--run-panel":
        # Packaged app acting as the Python for a code panel (see render._command).
        import traceback
        from figstudio import runner
        try:
            runner.main(sys.argv[2])
        except BaseException:
            traceback.print_exc()
            sys.exit(1)
        sys.exit(0)
    from figstudio.gui.app import main
    raise SystemExit(main())
