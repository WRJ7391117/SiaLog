"""Make a reproducible source archive without collecting runtime files."""
import hashlib
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PLUGIN = "plugins/sialog"
SKILL = PLUGIN + "/skills/sialog"
FILES = [
    ".agents/plugins/marketplace.json", ".gitignore", "LICENSE", "README.md",
    "README.en.md", "docs/guide.md",
    "release.py", "voice", "tests/test_listener.js", "tests/test_macos.py",
    "tests/test_voice.py", PLUGIN + "/.codex-plugin/plugin.json",
    PLUGIN + "/LICENSE", PLUGIN + "/plugin.json", PLUGIN + "/hooks/hooks.json",
    PLUGIN + "/scripts/records.py", PLUGIN + "/scripts/speech.py",
    PLUGIN + "/scripts/voice.py", SKILL + "/SKILL.md", SKILL + "/LICENSE",
    SKILL + "/agents/openai.yaml", SKILL + "/voice.md",
    SKILL + "/scripts/control.zsh", SKILL + "/scripts/control.py", SKILL + "/scripts/listener.js",
]


def build():
    version = json.loads((ROOT / PLUGIN / "plugin.json").read_text())["version"]
    folder = ROOT / "dist"
    folder.mkdir(exist_ok=True)
    name = "SiaLog-" + version
    archive = folder / (name + ".zip")
    with zipfile.ZipFile(archive, "w") as bundle:
        for relative in sorted(FILES):
            source = ROOT / relative
            if source.resolve() != source:
                raise ValueError("Refusing to bundle a symlink: " + relative)
            entry = zipfile.ZipInfo(name + "/" + relative)
            entry.create_system = 3
            entry.external_attr = (0o100755 if relative == "voice" else 0o100644) << 16
            bundle.writestr(entry, source.read_bytes(), zipfile.ZIP_DEFLATED)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    (folder / (archive.name + ".sha256")).write_text(digest + "  " + archive.name + "\n")
    print(archive, digest)


if __name__ == "__main__":
    build()
