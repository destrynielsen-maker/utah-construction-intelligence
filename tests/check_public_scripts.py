"""Check the scripts embedded in public HTML before deploying the dashboard."""
from html.parser import HTMLParser
from pathlib import Path
import subprocess


class InlineScripts(HTMLParser):
    def __init__(self):
        super().__init__()
        self.start_line = 0
        self.mode = None
        self.content = []
        self.scripts = []

    def handle_starttag(self, tag, attrs):
        if tag != "script":
            return
        attributes = dict(attrs)
        mime = (attributes.get("type") or "").strip().casefold()
        if "src" not in attributes and mime in {"", "module", "text/javascript", "application/javascript"}:
            self.start_line = self.getpos()[0]
            self.mode = "module" if mime == "module" else "commonjs"
            self.content = []

    def handle_data(self, data):
        if self.mode is not None:
            self.content.append(data)

    def handle_endtag(self, tag):
        if tag == "script" and self.mode is not None:
            self.scripts.append((self.start_line, self.mode, "".join(self.content)))
            self.mode = None


def main():
    public = Path(__file__).resolve().parents[1] / "public"
    for page in sorted(public.rglob("*.html")):
        parser = InlineScripts()
        parser.feed(page.read_text(encoding="utf-8"))
        parser.close()
        for line, mode, source in parser.scripts:
            check = subprocess.run(
                ["node", "--check", f"--input-type={mode}"], input=source, text=True, capture_output=True,
            )
            if check.returncode:
                raise SystemExit(f"{page.relative_to(public)}:{line}\n{check.stderr}")
    for script in sorted(public.rglob("*.js")):
        subprocess.run(["node", "--check", str(script)], check=True)


if __name__ == "__main__":
    main()
