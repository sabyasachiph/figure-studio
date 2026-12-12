import sys

if __name__ == "__main__":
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
