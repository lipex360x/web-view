import subprocess
from pathlib import Path
from zipfile import ZipFile


def test_wheel_includes_typing_marker(tmp_path: Path) -> None:
    project = Path(__file__).resolve().parents[1]
    subprocess.run(
        ["uv", "build", "--wheel", "--out-dir", str(tmp_path)],
        cwd=project,
        check=True,
        capture_output=True,
        text=True,
    )
    wheel = next(tmp_path.glob("*.whl"))
    with ZipFile(wheel) as archive:
        assert archive.read("web_view/py.typed") == b""
