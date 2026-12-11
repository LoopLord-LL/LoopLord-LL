"""Generate aggregate-only profile cards from GitHub's metadata API."""
import collections
import html
import json
import os
import pathlib
import re
import sys
import urllib.parse
import urllib.request

OWNER = "LoopLord-LL"
BASE = "https://api.github.com"
COLORS = {"TypeScript":"#3178c6","JavaScript":"#f1e05a","Python":"#3572a5","HTML":"#e34c26","CSS":"#663399","Shell":"#89e051","Java":"#b07219","Kotlin":"#a97bff","SQL":"#e38c00","C++":"#f34b7d","C#":"#178600","Dart":"#00b4ab","Go":"#00add8","Rust":"#dea584"}

class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None

def api(path, token):
    request = urllib.request.Request(BASE + path, headers={
        "Authorization": "Bearer " + token,
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "LoopLord-Profile-Analytics",
    })
    with urllib.request.build_opener(NoRedirect()).open(request, timeout=30) as response:
        return json.load(response)

def aggregate(token):
    totals = collections.Counter()
    count = stars = forks = 0
    seen = set()
    page = 1
    while True:
        repos = api(f"/user/repos?affiliation=owner&visibility=all&per_page=100&page={page}", token)
        if not isinstance(repos, list):
            raise ValueError("invalid repository response")
        for repo in repos:
            if repo["owner"]["login"].casefold() != OWNER.casefold() or repo["id"] in seen:
                continue
            seen.add(repo["id"])
            # Exclude this profile repository: its generated scripts and SVGs
            # should not distort the language distribution.
            if repo["name"].casefold() == OWNER.casefold():
                continue
            count += 1
            stars += int(repo["stargazers_count"])
            forks += int(repo["forks_count"])
            # Exclude forks from language mix, so copied code does not inflate it.
            if repo["fork"]:
                continue
            name = urllib.parse.quote(repo["name"], safe="")
            languages = api(f"/repos/{OWNER}/{name}/languages", token)
            for language, size in languages.items():
                if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9 .+#_()/+-]{0,49}", language) and isinstance(size, int) and size > 0:
                    totals[language] += size
        if len(repos) < 100:
            break
        page += 1
    if not count:
        raise ValueError("no accessible project repositories")
    return count, stars, forks, totals

def label(x, y, value, color="#c0caf5", size=14, weight="normal"):
    return f'<text x="{x}" y="{y}" fill="{color}" font-size="{size}" font-weight="{weight}">{html.escape(str(value))}</text>'

def card(title, body):
    return ('<svg xmlns="http://www.w3.org/2000/svg" width="450" height="235" viewBox="0 0 450 235" role="img">'
            '<rect x="1" y="1" width="448" height="233" rx="12" fill="#1a1b26" stroke="#30384e"/>'
            '<g font-family="Verdana, sans-serif">' + label(24, 35, title, "#7aa2f7", 19, "bold") +
            body + '</g></svg>\n')

def render(count, stars, forks, totals):
    stats = ""
    for y, name, value in [(79,"Owned project repositories",count),(119,"Stars earned",stars),(159,"Forks received",forks)]:
        stats += label(24,y,name) + label(340,y,value,"#7dcfff",19,"bold")
    stats += label(24,211,"Public + private • aggregate metadata only","#9aa5ce",11)
    total = sum(totals.values())
    language_body = ""
    if total:
        ranked = sorted(totals.items(),key=lambda item:(-item[1],item[0]))
        top = ranked[:5]
        remainder = total - sum(size for _,size in top)
        if remainder:
            top.append(("Other",remainder))
        x = 24.0
        for language,size in top:
            width = 402 * size / total
            color = COLORS.get(language,"#bb9af7")
            language_body += f'<rect x="{x:.3f}" y="53" width="{width:.3f}" height="10" fill="{color}"/>'
            x += width
        for index,(language,size) in enumerate(top):
            y = 86 + index * 21
            color = COLORS.get(language,"#bb9af7")
            language_body += f'<circle cx="29" cy="{y-4}" r="4" fill="{color}"/>'
            language_body += label(41,y,language,size=12)
            language_body += label(350,y,f"{100*size/total:.1f}%","#7dcfff",12)
    else:
        language_body += label(24,108,"No language data available.","#9aa5ce")
    language_body += label(24,221,"Code bytes • owned non-fork projects","#9aa5ce",10)
    return card("GitHub Stats",stats),card("Most Used Languages",language_body)

def main():
    token = os.environ.get("PROFILE_STATS_TOKEN")
    if not token:
        raise ValueError("missing secret")
    stats, languages = render(*aggregate(token))
    out = pathlib.Path("assets")
    out.mkdir(exist_ok=True)
    (out/"github-stats.svg").write_text(stats,encoding="utf-8")
    (out/"top-languages.svg").write_text(languages,encoding="utf-8")

if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Never print API payloads, URLs, private names, or exception details.
        sys.exit("Profile analytics failed. Check token validity and metadata access.")
