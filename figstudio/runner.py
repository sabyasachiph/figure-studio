"""Render a single panel in the selected Python interpreter."""

import json
import os
import sys
import traceback
import warnings


def main(job_path: str) -> None:
    """Run the panel code and save the current figure at the requested size."""
    import matplotlib

    with open(job_path, encoding="utf-8") as stream:
        job = json.load(stream)

    width, height = job["width_mm"], job["height_mm"]
    size = (width / 25.4, height / 25.4)
    for key, value in job["rc"].items():
        try:
            matplotlib.rcParams[key] = value
        except Exception as exc:
            warnings.warn("Ignoring rcParam {}: {}".format(key, exc))

    matplotlib.use("Agg")
    matplotlib.rcParams["figure.figsize"] = size
    import matplotlib.pyplot as plt

    plt.close("all")
    if job.get("workdir"):
        os.chdir(job["workdir"])
        sys.path.insert(0, os.getcwd())

    namespace = {
        "__name__": "__main__",
        "FIG_WIDTH_MM": width,
        "FIG_HEIGHT_MM": height,
        "FIG_SIZE": size,
    }
    exec(job["code"], namespace)
    if not plt.get_fignums():
        raise RuntimeError("The code did not create a figure.")

    fig = plt.gcf()
    fig.set_size_inches(*size)
    # A style applied by the panel may have enabled automatic cropping.
    with matplotlib.rc_context({"savefig.bbox": None}):
        fig.savefig(job["out_pdf"], format="pdf")
        fig.savefig(job["out_png"], format="png", dpi=job.get("preview_dpi", 150))


if __name__ == "__main__":
    try:
        main(sys.argv[1])
    except BaseException:
        traceback.print_exc()
        sys.exit(1)
