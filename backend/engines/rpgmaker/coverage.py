"""检查 game_messages.csv 对项目条目的覆盖率（精确 + Partial Matching）。"""

import re
from collections import Counter, deque

from . import hendrix

KANA_RE = re.compile(r"[\u3040-\u30ff]")


def normalize(text):
    return str(text or "").replace("\r\n", "\n").replace("\r", "\n")


class AhoCorasick:
    """纯 Python Aho-Corasick，仅判断文本中是否出现任一字典键。"""

    def __init__(self, keys):
        self.next = [{}]
        self.fail = [0]
        self.out = [False]
        for key in keys:
            if not key:
                continue
            node = 0
            for ch in key:
                nxt = self.next[node].get(ch)
                if nxt is None:
                    nxt = len(self.next)
                    self.next[node][ch] = nxt
                    self.next.append({})
                    self.fail.append(0)
                    self.out.append(False)
                node = nxt
            self.out[node] = True
        self._build()

    def _build(self):
        q = deque()
        for _ch, u in self.next[0].items():
            self.fail[u] = 0
            q.append(u)
        while q:
            r = q.popleft()
            for ch, u in self.next[r].items():
                f = self.fail[r]
                while f and ch not in self.next[f]:
                    f = self.fail[f]
                self.fail[u] = self.next[f].get(ch, 0)
                self.out[u] = self.out[u] or self.out[self.fail[u]]
                q.append(u)

    def search(self, text):
        node = 0
        for ch in text:
            while node and ch not in self.next[node]:
                node = self.fail[node]
            node = self.next[node].get(ch, 0)
            if self.out[node]:
                return True
        return False


def effective_pairs(csv_rows):
    """只保留有效译文（非空且不同于原文），返回 {原文: 译文}。"""
    pairs = {}
    for row in csv_rows:
        source = (row.get("Original") or row.get("jp") or "").strip()
        translation = (row.get("zh_TW") or "").strip()
        if source and translation and translation != source:
            pairs[normalize(source)] = normalize(translation)
    return pairs


def compute_coverage(entries, csv_rows, limit=100):
    pairs = effective_pairs(csv_rows)
    ac = AhoCorasick(pairs.keys())
    exact = partial = uncovered = uncovered_kana = 0
    kana_entries = db_translated = 0
    by_kind = Counter()
    by_kind_uncovered = Counter()
    uncovered_rows = []

    for entry in entries:
        kind = entry.get("kind") or ""
        source = normalize(entry.get("source"))
        stripped = source.strip()
        has_kana = bool(KANA_RE.search(source))
        by_kind[kind] += 1
        if has_kana:
            kana_entries += 1
        if (entry.get("translation") or "").strip():
            db_translated += 1
        covered = False
        if stripped in pairs:
            exact += 1
            covered = True
        elif ac.search(source):
            partial += 1
            covered = True
        if not covered:
            uncovered += 1
            by_kind_uncovered[kind] += 1
            if has_kana:
                uncovered_kana += 1
            if limit is None or len(uncovered_rows) < limit:
                uncovered_rows.append(
                    {
                        "id": entry.get("id"),
                        "kind": kind,
                        "file": entry.get("file") or "",
                        "json_path": entry.get("json_path") or "",
                        "source": source,
                    }
                )

    total = len(entries)
    return {
        "entries": total,
        "kana_entries": kana_entries,
        "csv_rows": len(csv_rows),
        "csv_effective": len(pairs),
        "exact": exact,
        "partial": partial,
        "uncovered": uncovered,
        "uncovered_kana": uncovered_kana,
        "db_translated": db_translated,
        "coverage_ratio": round((exact + partial) / total, 3) if total else 0.0,
        "by_kind": {
            k: {"total": by_kind[k], "uncovered": by_kind_uncovered.get(k, 0)} for k in by_kind
        },
        "uncovered_samples": uncovered_rows,
    }


def load_csv_rows(layout):
    if not layout.csv_path.is_file():
        return []
    try:
        _, rows = hendrix.read_csv(layout.csv_path)
        return rows
    except ValueError:
        return []
