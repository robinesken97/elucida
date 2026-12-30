"""Prüflauf vor der Veröffentlichung kontrollieren (für den Release-Job in build.yml): python tools/check_run.py <Lauf> <Commit>

Der Release-Job übernimmt die Pakete dieses Laufs nur, wenn er zu build.yml gehört, genau diesen Commit gebaut hat und alle vier
Builds samt vollem Selbsttest (Windows und Linux, je vier Teile; Apple Silicon nur mit mac_full, dann zählt er über das
Ergebnis des Laufs) grün sind. Braucht gh mit Leserecht (in CI: GH_TOKEN)."""
import json
import subprocess
import sys

BUILDS = ("windows-x64", "macos-arm64", "macos-x64", "linux-x64")
JOBS = BUILDS + tuple(f"selftest {label} {part}/4" for label in ("windows-x64", "linux-x64") for part in (1, 2, 3, 4))


def problems(run, jobs, artifacts, sha):
    """Gründe, die Pakete des Laufs nicht zu veröffentlichen; leer = in Ordnung."""
    out = []
    if run["path"].split("@")[0] != ".github/workflows/build.yml":
        out.append(f"anderer Ablauf: {run['path']}")
    if run["head_sha"] != sha:
        out.append(f"anderer Commit: geprüft {run['head_sha']}, veröffentlicht würde {sha}")
    if run["status"] != "completed" or run["conclusion"] != "success":
        out.append(f"Lauf nicht grün: {run['status']}, {run['conclusion']}")
    done = {j["name"]: j["conclusion"] for j in jobs}
    out += [f"{name}: {done.get(name, 'fehlt')}" for name in JOBS if done.get(name) != "success"]
    kept = {a["name"] for a in artifacts if not a["expired"]}
    out += [f"Paket fehlt oder ist abgelaufen: Elucida-{label}" for label in BUILDS if f"Elucida-{label}" not in kept]
    return out


def api(path):
    return json.loads(subprocess.run(["gh", "api", path], check=True, capture_output=True, encoding="utf-8").stdout)


def main(run_id, sha, repo):
    if not run_id.isdigit():
        sys.exit(f"Keine Laufnummer: {run_id}")
    base = f"repos/{repo}/actions/runs/{run_id}"
    bad = problems(api(base), api(base + "/jobs?filter=latest&per_page=100")["jobs"],
                   api(base + "/artifacts?per_page=100")["artifacts"], sha)
    if bad:
        sys.exit(f"Lauf {run_id} wird nicht veröffentlicht:\n" + "\n".join("- " + b for b in bad))
    print(f"Lauf {run_id}: {len(JOBS)} Jobs grün, Commit {sha}")


if __name__ == "__main__":
    import os
    main(sys.argv[1], sys.argv[2], os.environ.get("GITHUB_REPOSITORY", "robinesken97/elucida"))