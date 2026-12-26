#!/usr/bin/env python3
"""ste_lint.py - ASD-STE100 (Issue 9) style linter, register tagger, and
per-handoff-thread scorer for the Grokbot mesh. Standard library only.

Usage:
  python3 ste_lint.py FILE [FILE ...]            lint one or more messages
  python3 ste_lint.py --stdin                    lint text from stdin
  python3 ste_lint.py --thread PATH [...]        score handoff threads
  python3 ste_lint.py ... --json                 JSON output
  python3 ste_lint.py --thread ... --report-md OUT.md --report-json OUT.json

A thread PATH is a directory (one message per file, optional threads.json
mapping file names to threads), a JSONL file (one message per line with
"text", optional "id", "thread", "source"), a JSON list of such objects,
or a markdown file with messages separated by a line
"<!-- message id=... thread=... -->".

Exit code (single-message mode): 1 if any hard error, else 0.
"""
import argparse
import json
import os
import re
import sys

VERSION = "0.1.0"
LANES = ("ste-core", "nuance", "casual")
TARGET_MIX = {"ste-core": 50.0, "nuance": 30.0, "casual": 20.0}
THREAD_FLOOR = 50.0  # percent ste-core, weighted by words (primary)
PROCEDURAL_LIMIT = 20
DESCRIPTIVE_LIMIT = 25
PARAGRAPH_LIMIT = 6

# ---------------------------------------------------------------- lexicons
SLANG = ["bro", "dude", "lol", "lmao", "tbh", "ngl", "imo", "imho", "btw",
         "idk", "omg", "gonna", "wanna", "gotta", "kinda", "sorta",
         "yep", "nope", "yo", "nah", "wtf", "bruh", "fam"]

# Unapproved or discouraged word -> suggested replacement. This is a mesh
# list in original wording. It is not a copy of the ASD dictionary.
UNAPPROVED = {
    "ensure": "make sure",
    "ensures": "make sure",
    "ensuring": "make sure",
    "utilize": "use",
    "utilizes": "use",
    "utilizing": "use",
    "utilization": "use",
    "prior to": "before",
    "via": "through / with",
    "however": "but",
    "therefore": "so",
    "thus": "so",
    "hence": "so",
    "commence": "start",
    "terminate": "stop",
    "verify": "check",
    "verifies": "check",
    "leverage": "use",
    "facilitate": "help",
    "regarding": "about",
    "concerning": "about",
    "in order to": "to",
    "additionally": "also",
    "furthermore": "also",
    "moreover": "also",
    "subsequently": "then",
    "whilst": "while",
    "amongst": "among",
    "shall": "must",
    "obtain": "get",
    "assist": "help",
    "require": "need / must",
    "requires": "needs / must",
    "attempt": "try",
    "initiate": "start",
    "finalize": "complete",
    "sufficient": "enough",
    "numerous": "many",
    "approximately": "about",
    "e.g.": "for example",
    "i.e.": "that is",
    "etc.": "and so on",
    "perform": "do",
    "upon": "on / when",
    "due to the fact that": "because",
    "in the event that": "if",
    "with regard to": "about",
}

PHRASAL_VERBS = [
    "set up", "sets up", "carry out", "carries out", "check out",
    "figure out", "point out", "roll out", "roll back", "roll with",
    "kick off", "shut down", "start up", "follow up", "back up",
    "clean up", "pick up", "spin up", "tear down", "go ahead",
    "reach out", "fill in", "fill out", "turn on", "turn off",
    "wrap up", "look into", "bring up", "hand off", "hand over",
    "write up", "lock in", "opt in", "opt out",
]

NUANCE_MARKERS = [
    "because", "although", "though", "whereas", "while", "unless",
    "however", "trade-off", "tradeoff", "trade-offs", "rationale",
    "reason", "reasons", "instead", "rather", "alternatively",
    "alternative", "alternatives", "on the other hand", "versus", "vs",
    "compared", "risk", "risks", "might", "may", "could", "likely",
    "unlikely", "perhaps", "possibly", "whether", "why", "depends",
    "nuance", "argue", "debate", "disagree", "disputed", "concern",
    "concerns", "implication", "implications", "in contrast", "even if",
    "even though", "despite", "nevertheless", "arguably", "assumption",
    "hypothesis",
]

CASUAL_MARKERS = [
    "hey", "hi", "hello", "thanks", "thank you", "cheers", "cool",
    "nice", "great", "awesome", "ok", "okay", "sounds good", "got it",
    "no worries", "all good", "haha", "yeah", "check-in", "heads up",
    "heads-up", "good luck", "welcome",
]

IMPERATIVE_VERBS = set("""
add allow apply ask avoid build call change check choose cite close collect
commit compare complete compute confirm connect continue copy count create
cut delete deploy disable do download edit enable enter examine execute exit
export extract fetch fill find fix follow generate get give go hash hold
identify import include inspect install keep kill label lint list load log
look make mark measure merge move name note open pick post prepare print pull
push put read rebase record reject remove rename repeat replace report rerun
reset restart restore return review roll route run save say scan see select
send set show sign split start state stay stop submit tag tell test treat try
update upload use verify wait watch write clone pin refresh drop queue lock
unlock confirm
""".split())

STOPWORDS = set("""
a an the and or but if then than that this these those of to in on at by for
from with without as is are was were be been being it its they them their we
our you your he she his her not no do does did done can could may might must
shall should will would has have had so such each every any all some more
most less least only also too very just into over under after before when
where which who whom whose what why how there here up down out off about
again once between both same other another per via because although while
until unless whether nor yet either neither one two three i me my
""".split())

IRREGULAR_PARTICIPLES = set("""
written done made seen given taken known shown built sent held kept left
found run set put cut read split chosen broken driven frozen hidden thrown
drawn grown paid laid said told sold brought bought caught taught thought
begun won lost meant spent
""".split())

CONTRACTION_RE = re.compile(
    r"\b(?:[A-Za-z]+n['\u2019]t|[A-Za-z]+['\u2019](?:re|ve|ll|d|m)|"
    r"(?:it|that|there|here|what|who|where|when|why|how|let|he|she|one|"
    r"this)['\u2019]s)\b", re.IGNORECASE)

URL_RE = re.compile(r"(?:https?://|www\.)[^\s)>\]]+")
INLINE_CODE_RE = re.compile(r"`+[^`\n]+`+")
PAREN_RE = re.compile(r"\([^()\n]*\)")
QUOTE_RE = re.compile(r"\"[^\"\n]+\"|\u201c[^\u201d\n]+\u201d")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
TABLE_SEP_RE = re.compile(
    r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s")
LIST_RE = re.compile(r"^\s*(?:[-*+]|\d+[.)])\s+")
QUOTE_LINE_RE = re.compile(r"^\s*>")
HR_RE = re.compile(r"^\s*(?:-{3,}|\*{3,}|_{3,})\s*$")
REGISTER_TAG_RE = re.compile(
    r"\[register:\s*(ste-core|nuance|casual)\s*\]", re.IGNORECASE)
PLACEHOLDER = "\u00a7"  # a collapsed one-word span


# ---------------------------------------------------------------- masking
def _collapse(pattern, text):
    return pattern.sub(" X" + PLACEHOLDER + " ", text)


def preprocess(text):
    """Return (lines, kinds). Exempt regions are blanked but keep their
    line numbers. Inline code, URLs, parentheses, and quoted text collapse
    to one word token each."""
    raw_lines = text.splitlines()
    lines, kinds = [], []
    in_fence = False
    stripped_all = text.strip()
    is_json = False
    if stripped_all[:1] in "{[":
        try:
            json.loads(stripped_all)
            is_json = True
        except Exception:
            is_json = False
    for ln in raw_lines:
        if FENCE_RE.match(ln):
            in_fence = not in_fence
            lines.append("")
            kinds.append("exempt")
            continue
        if in_fence or is_json:
            lines.append("")
            kinds.append("exempt")
            continue
        if not ln.strip():
            lines.append("")
            kinds.append("blank")
            continue
        if (TABLE_SEP_RE.match(ln) and "-" in ln) or HR_RE.match(ln) \
                or QUOTE_LINE_RE.match(ln):
            lines.append("")
            kinds.append("exempt")  # separator, rule, or quoted ruling
            continue
        kind = "prose"
        body = ln
        if HEADING_RE.match(ln):
            kind = "heading"
            body = HEADING_RE.sub("", ln)
        elif LIST_RE.match(ln):
            kind = "list"
            body = LIST_RE.sub("", ln)
        elif ln.lstrip().startswith("|"):
            kind = "table"
        body = _collapse(INLINE_CODE_RE, body)
        body = _collapse(URL_RE, body)
        prev = None
        while prev != body:
            prev = body
            body = _collapse(PAREN_RE, body)
        body = _collapse(QUOTE_RE, body)
        body = REGISTER_TAG_RE.sub(" ", body)
        lines.append(body)
        kinds.append(kind)
    return lines, kinds


def words_of(s):
    out = []
    for t in re.findall(r"\S+", s):
        t2 = t.strip("*_~|")
        if re.search("[A-Za-z0-9" + PLACEHOLDER + "]", t2):
            out.append(t2)
    return out


def split_sentences(s):
    s = s.replace("|", " . ")
    res = []
    for p in re.split(r"(?<=[.!?])(?:\s+|$)", s):
        p = p.strip()
        if p and p not in {".", "!", "?"}:
            res.append(p)
    return res


def first_word(sentence):
    ws = words_of(sentence)
    if not ws:
        return ""
    return re.sub(r"[^A-Za-z-]", "", ws[0]).lower()


def is_procedural(sentence, kind):
    """A list item or a sentence that starts with a command verb."""
    return first_word(sentence) in IMPERATIVE_VERBS


# ---------------------------------------------------------------- lint
def _phrase_hits(text_lower, phrases):
    hits = []
    for ph in phrases:
        pat = r"(?<![\w-])" + re.escape(ph) + r"(?![\w-])"
        for m in re.finditer(pat, text_lower):
            hits.append(ph)
    return hits


def lint_text(text, register=None):
    lines, kinds = preprocess(text)
    findings = []
    total_words = 0

    def add(line, rule, sev, msg, snippet):
        findings.append({"line": line, "rule": rule, "severity": sev,
                         "message": msg, "text": snippet.strip()[:160]})

    para_start = None
    para_sentences = 0

    def close_para():
        nonlocal para_start, para_sentences
        if para_start is not None and para_sentences > PARAGRAPH_LIMIT:
            add(para_start, "6.6", "warning",
                "paragraph has %d sentences (max 6)" % para_sentences, "")
        para_start = None
        para_sentences = 0

    for i, (body, kind) in enumerate(zip(lines, kinds), start=1):
        if kind != "prose":
            close_para()
        if kind in ("blank", "exempt") or not body.strip():
            continue
        if kind == "prose" and para_start is None:
            para_start = i
        total_words += len(words_of(body))

        for _ in re.finditer(";", body):
            add(i, "8.1", "error", "semicolon is not permitted", body)
        for m in CONTRACTION_RE.finditer(body):
            add(i, "4.2", "error", "contraction '%s'" % m.group(0), body)

        for s in split_sentences(body):
            sw = words_of(s)
            n = len(sw)
            if kind == "prose":
                para_sentences += 1
            proc = kind in ("list", "prose", "table") and \
                is_procedural(s, kind)
            if proc and n > PROCEDURAL_LIMIT:
                add(i, "5.1", "error",
                    "procedural sentence has %d words (max 20)" % n, s)
            elif not proc and n > DESCRIPTIVE_LIMIT:
                add(i, "6.3", "error",
                    "descriptive sentence has %d words (max 25)" % n, s)

            toks = ["|" if w.strip("*_")[:1] in ",;/" else
                    PLACEHOLDER if PLACEHOLDER in w else
                    re.sub(r"[^a-z-]", "", w.lower()) for w in sw]
            brk = [w.rstrip("*_").endswith((",", ";", "/")) or
                   w.strip("*_") in (",", ";", "/", "->", "=", "+")
                   for w in sw]
            for j in range(len(toks) - 1):
                if toks[j] in ("is", "are", "was", "were", "be", "been",
                               "being"):
                    k = j + 1
                    if k < len(toks) and toks[k] in (
                            "not", "also", "still", "already", "now"):
                        k += 1
                    if k < len(toks):
                        w = toks[k]
                        if w in IRREGULAR_PARTICIPLES or (
                                w.endswith("ed") and len(w) > 3):
                            add(i, "3.6", "warning",
                                "possible passive voice '%s %s'" %
                                (toks[j], w), s)
                            break
            for j in range(1, len(toks) - 1):
                w = toks[j]
                nxt = toks[j + 1]
                if not (w.endswith("ing") and len(w) > 4):
                    continue
                if toks[j - 1] in ("is", "are", "was", "were", "be",
                                   "been", "being", "am"):
                    continue
                if w in ("during", "nothing", "something", "anything",
                         "everything", "string", "spring", "thing",
                         "morning", "evening"):
                    continue
                if nxt and nxt not in STOPWORDS and not nxt.endswith("ly"):
                    add(i, "3.5", "warning",
                        "possible -ing modifier '%s %s'" % (w, nxt), s)
                    break
            run = best = 0
            for w, b in zip(toks, brk):
                if w and w != PLACEHOLDER and w not in STOPWORDS \
                        and not w.endswith("ly"):
                    run += 1
                    best = max(best, run)
                else:
                    run = 0
                if b:
                    run = 0
            if best > 3:
                add(i, "2.1", "warning",
                    "possible noun cluster of %d words (max 3)" % best, s)

        low = body.lower()
        for ph, repl in UNAPPROVED.items():
            for _ in _phrase_hits(low, [ph]):
                add(i, "1.1", "warning",
                    "unapproved word '%s', use '%s'" % (ph, repl), body)
        for ph in _phrase_hits(low, PHRASAL_VERBS):
            add(i, "9.3", "warning", "possible phrasal verb '%s'" % ph,
                body)
    close_para()

    slang_hits = []
    for i, (body, kind) in enumerate(zip(lines, kinds), start=1):
        if kind in ("blank", "exempt") or not body.strip():
            continue
        for ph in _phrase_hits(body.lower(), SLANG):
            slang_hits.append((i, ph, body))
    slang_sev = "error" if register == "ste-core" else "info"
    for i, ph, body in slang_hits:
        add(i, "1.10", slang_sev,
            "slang '%s'%s" % (ph, " in ste-core" if slang_sev == "error"
                              else " (outside ste-core)"), body)

    hard = sum(1 for f in findings if f["severity"] == "error")
    warn = sum(1 for f in findings if f["severity"] == "warning")

    def per100(c):
        return round(100.0 * c / total_words, 2) if total_words else 0.0
    return {
        "words": total_words,
        "hard_errors": hard,
        "warnings": warn,
        "hard_per_100w": per100(hard),
        "warnings_per_100w": per100(warn),
        "slang_hits": len(slang_hits),
        "findings": sorted(findings, key=lambda f: (f["line"], f["rule"])),
    }


# ---------------------------------------------------------------- tagger
def tag_register(text):
    """Classify a message into ste-core, nuance, or casual."""
    m = REGISTER_TAG_RE.search(text)
    explicit = m.group(1).lower() if m else None
    lines, kinds = preprocess(text)
    body = "\n".join(l for l, k in zip(lines, kinds)
                     if k not in ("blank", "exempt"))
    low = body.lower()
    n = max(len(words_of(body)), 1)
    content = [k for k in kinds if k not in ("blank", "exempt")]
    n_lines = max(len(content), 1)
    list_share = sum(1 for k in content if k == "list") / n_lines
    table_share = sum(1 for k in content if k == "table") / n_lines

    slang = _phrase_hits(low, SLANG)
    casual = _phrase_hits(low, CASUAL_MARKERS)
    contractions = CONTRACTION_RE.findall(body)
    emoji = re.findall("[\U0001F300-\U0001FAFF\u2600-\u27BF]", text)
    nuance = _phrase_hits(low, NUANCE_MARKERS)
    sentences = []
    for l, k in zip(lines, kinds):
        if k in ("blank", "exempt", "heading"):
            continue
        sentences.extend(split_sentences(l))
    ns = max(len(sentences), 1)
    avg_len = sum(len(words_of(s)) for s in sentences) / ns
    questions = body.count("?")
    imp_share = sum(1 for s in sentences
                    if first_word(s) in IMPERATIVE_VERBS) / ns
    struct = len(re.findall(
        r"\b(?:held|disputed|blocked|confirmed|observed|inferred|open|"
        r"sha256|verdict|rule-conflict|do not|must|report to)\b", low))

    nuance_rate = 100.0 * len(nuance) / n
    scores = {"ste-core": 1.0, "nuance": 0.0, "casual": 0.0}
    reasons = []
    if slang:
        scores["casual"] += 3.0 + min(len(slang), 3)
        reasons.append("%d slang word(s)" % len(slang))
    if casual or contractions or emoji:
        c = len(casual) + len(contractions) + len(emoji)
        scores["casual"] += min(100.0 * c / n, 4.0) + 0.5
        reasons.append("%d casual marker(s), contraction(s), emoji" % c)
    if n < 40 and list_share == 0 and struct == 0 and not nuance:
        scores["casual"] += 0.8
        reasons.append("short message, no structure or nuance markers")
    if nuance:
        scores["nuance"] += min(nuance_rate * 1.2, 5.0)
        reasons.append("%d nuance marker(s) (%.1f per 100 words)" %
                       (len(nuance), nuance_rate))
    if avg_len > 22:
        scores["nuance"] += 1.0
        reasons.append("long average sentence (%.1f words)" % avg_len)
    if questions:
        scores["nuance"] += min(questions * 0.5, 1.5)
        reasons.append("%d question(s)" % questions)
    scores["ste-core"] += 3.0 * list_share + 1.5 * table_share
    scores["ste-core"] += 3.0 * imp_share
    scores["ste-core"] += min(100.0 * struct / n, 3.0) * 0.8
    if avg_len <= 20:
        scores["ste-core"] += 1.0
    if list_share > 0.3:
        reasons.append("%.0f%% list lines" % (100 * list_share))
    if imp_share > 0.2:
        reasons.append("%.0f%% command sentences" % (100 * imp_share))
    if struct:
        reasons.append("%d structure or verdict marker(s)" % struct)

    ranked = sorted(scores.items(), key=lambda kv: -kv[1])
    detected = ranked[0][0]
    margin = ranked[0][1] - ranked[1][1]
    total = sum(scores.values()) or 1.0
    conf = round(min(0.5 + margin / total, 0.99), 2)
    return {
        "explicit": explicit,
        "detected": detected,
        "effective": explicit or detected,
        "drift": bool(explicit and explicit != detected),
        "confidence": conf,
        "reason": "; ".join(reasons) if reasons else "no strong markers",
        "scores": {k: round(v, 2) for k, v in scores.items()},
    }


def analyze_message(text, msg_id=None, thread=None, source=None):
    tag = tag_register(text)
    lint = lint_text(text, register=tag["effective"])
    out = {"id": msg_id, "thread": thread, "source": source}
    out.update(tag)
    out.update(lint)
    return out


# ---------------------------------------------------------------- threads
def _read(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        return fh.read()


def _extract_json_result(path):
    t = _read(path)
    if path.endswith(".json"):
        try:
            d = json.loads(t)
            if isinstance(d, dict) and isinstance(d.get("result"), str):
                return d["result"]
        except Exception:
            pass
    return t


def load_thread_input(path):
    msgs = []
    if os.path.isdir(path):
        mapping = {}
        p = os.path.join(path, "threads.json")
        if os.path.exists(p):
            data = json.loads(_read(p))
            mapping = data.get("files", data)
        default_thread = os.path.basename(os.path.normpath(path))
        for f in sorted(os.listdir(path)):
            fp = os.path.join(path, f)
            if f == "threads.json" or f.startswith(".") or \
                    not os.path.isfile(fp):
                continue
            meta = mapping.get(f, {})
            if isinstance(meta, str):
                meta = {"thread": meta}
            msgs.append({"id": meta.get("id", f),
                         "thread": meta.get("thread", default_thread),
                         "source": meta.get("source", fp),
                         "text": _extract_json_result(fp)})
        return msgs
    text = _read(path)
    base = os.path.basename(path)
    if path.endswith(".jsonl") or path.endswith(".json"):
        if path.endswith(".jsonl"):
            items = [json.loads(l) for l in text.splitlines() if l.strip()]
        else:
            data = json.loads(text)
            items = data.get("messages", []) if isinstance(data, dict) \
                else data
        for i, d in enumerate(items, start=1):
            msgs.append({"id": d.get("id", "item-%d" % i),
                         "thread": d.get("thread", base),
                         "source": d.get("source", "%s#%d" % (path, i)),
                         "text": d.get("text", "")})
        return msgs
    parts = re.split(r"^<!--\s*message\b(.*?)-->\s*$", text, flags=re.M)
    if len(parts) > 1:
        idx = 0
        for j in range(1, len(parts), 2):
            idx += 1
            attrs = {k: v.strip('"') for k, v in
                     re.findall(r"(\w+)=(\"[^\"]*\"|\S+)", parts[j])}
            msgs.append({"id": attrs.get("id", "msg-%d" % idx),
                         "thread": attrs.get("thread", base),
                         "source": attrs.get("source", path),
                         "text": parts[j + 1]})
        return msgs
    msgs.append({"id": base, "thread": base, "source": path,
                 "text": text})
    return msgs


def _pct(a, b):
    return round(100.0 * a / b, 1) if b else 0.0


def score_threads(messages):
    analyzed = [analyze_message(m["text"], m.get("id"), m.get("thread"),
                                m.get("source")) for m in messages]
    total_words = sum(a["words"] for a in analyzed)
    n = len(analyzed)
    lanes = {}
    for lane in LANES:
        ms = [a for a in analyzed if a["effective"] == lane]
        w = sum(a["words"] for a in ms)
        h = sum(a["hard_errors"] for a in ms)
        wn = sum(a["warnings"] for a in ms)
        lanes[lane] = {
            "messages": len(ms),
            "words": w,
            "share_by_messages_pct": _pct(len(ms), n),
            "share_by_words_pct": _pct(w, total_words),
            "target_pct": TARGET_MIX[lane],
            "hard_errors": h,
            "warnings": wn,
            "hard_per_100w": round(100.0 * h / w, 2) if w else 0.0,
            "warnings_per_100w": round(100.0 * wn / w, 2) if w else 0.0,
        }
    threads = {}
    for a in analyzed:
        threads.setdefault(a["thread"] or "default", []).append(a)
    rows = []
    for name, ms in threads.items():
        w = sum(a["words"] for a in ms)
        wc = sum(a["words"] for a in ms if a["effective"] == "ste-core")
        mc = sum(1 for a in ms if a["effective"] == "ste-core")
        bw, bm = _pct(wc, w), _pct(mc, len(ms))
        rows.append({
            "thread": name, "messages": len(ms),
            "message_ids": [a["id"] for a in ms], "words": w,
            "ste_core_density_by_words_pct": bw,
            "ste_core_density_by_messages_pct": bm,
            "floor_pct": THREAD_FLOOR,
            "result_by_words": "PASS" if bw >= THREAD_FLOOR else "FAIL",
            "result_by_messages": "PASS" if bm >= THREAD_FLOOR else "FAIL",
            "hard_errors": sum(a["hard_errors"] for a in ms),
            "warnings": sum(a["warnings"] for a in ms),
        })
    trig = {}
    for a in analyzed:
        for f in a["findings"]:
            pat = re.sub(r"\d+", "N", f["message"])
            key = (f["rule"], f["severity"], pat if f["rule"] not in
                   ("1.1", "9.3", "1.10", "4.2", "3.6", "3.5") else
                   re.sub(r"'[^']*'", "'..'", pat))
            t = trig.setdefault(key, {"rule": f["rule"],
                                      "severity": f["severity"],
                                      "pattern": key[2], "count": 0,
                                      "examples": {}})
            t["count"] += 1
            ex = re.search(r"(?<!\w)'(.+?)'(?!\w)", f["message"])
            if ex:
                t["examples"][ex.group(1)] = \
                    t["examples"].get(ex.group(1), 0) + 1
    top = []
    for t in trig.values():
        ex = sorted(t["examples"].items(), key=lambda kv: (-kv[1], kv[0]))
        top.append({"rule": t["rule"], "severity": t["severity"],
                    "pattern": t["pattern"], "count": t["count"],
                    "examples": ["%s (%d)" % kv for kv in ex[:6]]})
    top.sort(key=lambda t: (-t["count"], t["rule"]))
    ow = sum(a["words"] for a in analyzed if a["effective"] == "ste-core")
    om = sum(1 for a in analyzed if a["effective"] == "ste-core")
    overall_w, overall_m = _pct(ow, total_words), _pct(om, n)
    rows.sort(key=lambda r: str(r["thread"]))
    return {
        "tool": "ste_lint.py", "version": VERSION,
        "messages": n, "words": total_words, "lanes": lanes,
        "overall_ste_core_density_by_words_pct": overall_w,
        "overall_ste_core_density_by_messages_pct": overall_m,
        "overall_floor_result_by_words":
            "PASS" if overall_w >= THREAD_FLOOR else "FAIL",
        "threads": rows,
        "threads_passing_by_words": sum(
            1 for r in rows if r["result_by_words"] == "PASS"),
        "threads_total": len(rows),
        "top_triggers": top[:15],
        "drift_count": sum(1 for a in analyzed if a["drift"]),
        "explicit_tag_count": sum(1 for a in analyzed if a["explicit"]),
        "per_message": analyzed,
    }


def render_markdown(rep, title="STE thread report"):
    L = ["# " + title, ""]
    L.append("Tool: `ste_lint.py` v%s. Messages: %d. Words after "
             "exemptions: %d." % (rep["version"], rep["messages"],
                                 rep["words"]))
    L += ["", "## Lane split versus the 50-30-20 target", "",
          "| Lane | Messages | Share by messages % | Words | Share by "
          "words % | Target % | Hard errors | Warnings | Hard / 100w | "
          "Warnings / 100w |",
          "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|"]
    for lane in LANES:
        d = rep["lanes"][lane]
        L.append("| `%s` | %d | %.1f | %d | %.1f | %.0f | %d | %d | %.2f | "
                 "%.2f |" % (lane, d["messages"],
                             d["share_by_messages_pct"], d["words"],
                             d["share_by_words_pct"], d["target_pct"],
                             d["hard_errors"], d["warnings"],
                             d["hard_per_100w"], d["warnings_per_100w"]))
    L += ["", "## Per-handoff-thread STE density (floor: >= 50% ste-core)",
          "",
          "Overall ste-core density: %.1f%% by words (%s), %.1f%% by "
          "messages. Threads that pass by words: %d of %d." % (
              rep["overall_ste_core_density_by_words_pct"],
              rep["overall_floor_result_by_words"],
              rep["overall_ste_core_density_by_messages_pct"],
              rep["threads_passing_by_words"], rep["threads_total"]),
          "",
          "| Thread | Messages | Words | ste-core % by words | Result "
          "(words) | ste-core % by messages | Result (messages) | Hard "
          "errors | Warnings |",
          "|---|---:|---:|---:|---|---:|---|---:|---:|"]
    for t in rep["threads"]:
        L.append("| %s | %d | %d | %.1f | %s | %.1f | %s | %d | %d |" % (
            t["thread"], t["messages"], t["words"],
            t["ste_core_density_by_words_pct"], t["result_by_words"],
            t["ste_core_density_by_messages_pct"], t["result_by_messages"],
            t["hard_errors"], t["warnings"]))
    L += ["", "## Top lint triggers", "",
          "| Rule | Severity | Pattern | Count | Examples |",
          "|---|---|---|---:|---|"]
    for t in rep["top_triggers"]:
        L.append("| %s | %s | %s | %d | %s |" % (
            t["rule"], t["severity"], t["pattern"].replace("|", "/"),
            t["count"], ", ".join(t["examples"])))
    L += ["", "## Per-message register and lint", "",
          "| ID | Thread | Explicit | Detected | Effective | Conf. | "
          "Words | Hard | Warn | Source |",
          "|---|---|---|---|---|---:|---:|---:|---:|---|"]
    for a in rep["per_message"]:
        L.append("| %s | %s | %s | %s | %s | %.2f | %d | %d | %d | %s |" % (
            a["id"], a["thread"], a["explicit"] or "-", a["detected"],
            a["effective"], a["confidence"], a["words"], a["hard_errors"],
            a["warnings"], a["source"] or "-"))
    L.append("")
    return "\n".join(L)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("paths", nargs="*")
    ap.add_argument("--stdin", action="store_true")
    ap.add_argument("--thread", action="store_true",
                    help="score inputs as handoff threads")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--report-md")
    ap.add_argument("--report-json")
    ap.add_argument("--title", default="STE thread report")
    args = ap.parse_args(argv)

    if args.thread:
        msgs = []
        for p in args.paths:
            msgs.extend(load_thread_input(p))
        rep = score_threads(msgs)
        if args.report_json:
            with open(args.report_json, "w", encoding="utf-8") as fh:
                json.dump(rep, fh, indent=2, ensure_ascii=False)
        md = render_markdown(rep, args.title)
        if args.report_md:
            with open(args.report_md, "w", encoding="utf-8") as fh:
                fh.write(md + "\n")
        if args.json:
            print(json.dumps(rep, indent=2, ensure_ascii=False))
        elif not args.report_md:
            print(md)
        return 0

    results = []
    if args.stdin:
        results.append(analyze_message(sys.stdin.read(), "stdin",
                                       source="stdin"))
    for p in args.paths:
        results.append(analyze_message(_extract_json_result(p),
                                       os.path.basename(p), source=p))
    if args.json:
        print(json.dumps(results if len(results) != 1 else results[0],
                         indent=2, ensure_ascii=False))
    else:
        for r in results:
            print("== %s" % (r["source"] or r["id"]))
            print("register: effective=%s explicit=%s detected=%s "
                  "confidence=%.2f drift=%s (%s)" % (
                      r["effective"], r["explicit"] or "-", r["detected"],
                      r["confidence"], r["drift"], r["reason"]))
            print("words=%d hard_errors=%d (%.2f/100w) warnings=%d "
                  "(%.2f/100w)" % (r["words"], r["hard_errors"],
                                   r["hard_per_100w"], r["warnings"],
                                   r["warnings_per_100w"]))
            for f in r["findings"]:
                print("  L%d %s %s: %s | %s" % (
                    f["line"], f["severity"], f["rule"], f["message"],
                    f["text"][:90]))
    return 1 if any(r["hard_errors"] for r in results) else 0


if __name__ == "__main__":
    sys.exit(main())
