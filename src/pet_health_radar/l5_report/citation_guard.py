"""Citation guard · 让学术幻觉成为模板错误，而不是 runtime bug

ENGINEERING.md P3。
使用：所有 Jinja2 渲染必须通过 GuardedRenderer，它会：
  1. 注入 cite() / repo_link()
  2. 渲染完成后扫描残留占位，找到未解析引用即 raise
"""

from __future__ import annotations

import re

import jinja2

_UNRESOLVED_RE = re.compile(r"\[\[UNRESOLVED:([^\]]+)\]\]")


class UnresolvedCitation(RuntimeError):
    """模板里有占位没有被 cite()/repo_link() 解析成功。"""


class GuardedRenderer:
    def __init__(self, template_dir, known_dois: dict[str, str], known_repos: dict[str, str]):
        self.env = jinja2.Environment(
            loader=jinja2.FileSystemLoader(str(template_dir)),
            autoescape=False,
            undefined=jinja2.StrictUndefined,
        )
        self.known_dois = known_dois
        self.known_repos = known_repos

    def _cite(self, doi: str | None) -> str:
        if not doi:
            return "[[UNRESOLVED:missing_doi]]"
        key = doi.lower()
        if key in self.known_dois:
            ref = self.known_dois[key]
            return f"[{ref}](https://doi.org/{key})"
        return f"[[UNRESOLVED:{doi}]]"

    def _repo_link(self, full_name: str | None) -> str:
        if not full_name:
            return "[[UNRESOLVED:missing_repo]]"
        if full_name in self.known_repos:
            label = self.known_repos[full_name]
            return f"[{label}](https://github.com/{full_name})"
        return f"[[UNRESOLVED:{full_name}]]"

    def render(self, template_name: str, **ctx) -> str:
        tmpl = self.env.get_template(template_name)
        out = tmpl.render(cite=self._cite, repo_link=self._repo_link, **ctx)
        self._assert_resolved(out)
        return out

    def _assert_resolved(self, rendered: str) -> None:
        missing = _UNRESOLVED_RE.findall(rendered)
        if missing:
            raise UnresolvedCitation(
                f"Report has {len(missing)} unresolved reference(s): "
                f"{missing[:5]}{'...' if len(missing) > 5 else ''}"
            )
