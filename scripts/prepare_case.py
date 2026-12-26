#!/usr/bin/env python3
"""Prepare a Playground case: read case.json / task.md / resources.yaml, discover
materials, template, starting deck and constraints; write <work>/case_manifest.json.

Defensive by design: the exact case.json schema is provided by the platform at
runtime, so everything unknown is preserved verbatim in `case_raw` for the agent.
"""
import argparse
import json
import os
import re
import sys

MATERIAL_EXT = {".pdf", ".pptx", ".docx", ".md", ".txt", ".tex", ".csv", ".xlsx", ".png", ".jpg", ".jpeg"}
TEMPLATE_HINT = re.compile(r"template|master|theme|模板|母版", re.I)
START_HINT = re.compile(r"starting|initial|start[_-]?deck|base[_-]?deck|起始|初始", re.I)
CONSTRAINT_KEYS = {
    "audience": ["audience", "听众", "target_audience"],
    "time_minutes": ["time_minutes", "minutes", "duration_minutes", "time", "duration", "时长", "分钟"],
    "max_slides": ["max_slides", "slide_count", "slides", "num_slides", "slide_limit", "页数", "页数上限"],
    "language": ["language", "lang", "语言"],
}


def walk_strings(obj, prefix=""):
    """Yield (key_path, string_value) for every string in a nested structure."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from walk_strings(v, f"{prefix}.{k}" if prefix else str(k))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            yield from walk_strings(v, f"{prefix}[{i}]")
    elif isinstance(obj, str):
        yield prefix, obj


def resolve_path(s, input_dir):
    cand = s if os.path.isabs(s) else os.path.join(input_dir, s)
    if os.path.exists(cand):
        return os.path.normpath(cand)
    # try basename anywhere under input_dir
    base = os.path.basename(s.replace("\\", "/"))
    for root, _dirs, files in os.walk(input_dir):
        if base in files:
            return os.path.normpath(os.path.join(root, base))
    return None


def find_resources_yaml(input_dir):
    cands = [
        os.path.join(input_dir, "environment", "resources.yaml"),
        os.path.join(input_dir, "resources.yaml"),
        os.path.join(os.path.dirname(input_dir.rstrip("/\\")), "environment", "resources.yaml"),
        "/app/environment/resources.yaml",
        os.path.join(os.getcwd(), "environment", "resources.yaml"),
    ]
    for c in cands:
        if os.path.exists(c):
            return c
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="/input")
    ap.add_argument("--work", default="/app/work")
    ap.add_argument("--output", default="/app/output")
    args = ap.parse_args()
    input_dir, work = args.input, args.work
    os.makedirs(work, exist_ok=True)
    os.makedirs(args.output, exist_ok=True)

    case, case_path = {}, None
    for name in ("case.json", "input.json", "task.json"):
        p = os.path.join(input_dir, name)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                case = json.load(f)
            case_path = p
            break
    if case_path is None:
        for root, _d, files in os.walk(input_dir):
            for fn in files:
                if fn.endswith(".json"):
                    p = os.path.join(root, fn)
                    try:
                        with open(p, encoding="utf-8") as f:
                            data = json.load(f)
                        if isinstance(data, dict) and ("case_id" in data or "output_contract" in data or "materials" in data):
                            case, case_path = data, p
                            break
                    except Exception:
                        continue
            if case_path:
                break

    task_text = ""
    for name in ("task.md", "instruction.md", "README.md"):
        p = os.path.join(input_dir, name)
        if os.path.exists(p):
            with open(p, encoding="utf-8") as f:
                task_text += f.read() + "\n"

    # ---- materials ----
    materials, template, starting_deck = [], None, None
    seen = set()
    for root, _dirs, files in os.walk(input_dir):
        if "__pycache__" in root:
            continue
        for fn in sorted(files):
            ext = os.path.splitext(fn)[1].lower()
            if ext not in MATERIAL_EXT:
                continue
            p = os.path.normpath(os.path.join(root, fn))
            if p in seen:
                continue
            seen.add(p)
            entry = {"path": p, "name": fn, "ext": ext, "bytes": os.path.getsize(p)}
            if ext == ".pptx":
                if TEMPLATE_HINT.search(fn) and template is None:
                    template = p
                    entry["role"] = "template"
                elif START_HINT.search(fn) and starting_deck is None:
                    starting_deck = p
                    entry["role"] = "starting_deck"
                else:
                    entry["role"] = "deck_other"
            elif ext == ".pdf":
                entry["role"] = "paper"
            materials.append(entry)

    # paths referenced inside case.json (may live outside /input)
    referenced = []
    for key, s in walk_strings(case):
        if re.search(r"\.(pdf|pptx|docx|md|tex|csv|png|jpg)$", s, re.I):
            rp = resolve_path(s, input_dir)
            referenced.append({"key": key, "value": s, "resolved": rp})
            if rp and rp not in seen:
                seen.add(rp)
                ext = os.path.splitext(rp)[1].lower()
                entry = {"path": rp, "name": os.path.basename(rp), "ext": ext,
                         "bytes": os.path.getsize(rp), "role": "referenced", "case_key": key}
                if ext == ".pptx":
                    lk = key.lower()
                    if "template" in lk or "master" in lk:
                        template = template or rp
                        entry["role"] = "template"
                    elif "start" in lk or "initial" in lk or "base" in lk:
                        starting_deck = starting_deck or rp
                        entry["role"] = "starting_deck"
                materials.append(entry)
    # explicit template/deck fields even if path lacked extension hints
    for key, s in walk_strings(case):
        lk = key.lower()
        if s and isinstance(s, str) and ("template" in lk or "母版" in lk or "模板" in lk):
            rp = resolve_path(s, input_dir)
            if rp and rp.endswith(".pptx"):
                template = template or rp
        if s and isinstance(s, str) and ("starting_deck" in lk or "start_deck" in lk):
            rp = resolve_path(s, input_dir)
            if rp and rp.endswith(".pptx"):
                starting_deck = starting_deck or rp

    # ---- constraints ----
    constraints = {}
    for canon, keys in CONSTRAINT_KEYS.items():
        for key, s in walk_strings(case):
            leaf = key.split(".")[-1].split("[")[0].lower()
            if leaf in keys and s:
                constraints.setdefault(canon, s)
        # numeric fields
    def walk_num(obj, prefix=""):
        if isinstance(obj, dict):
            for k, v in obj.items():
                yield from walk_num(v, f"{prefix}.{k}" if prefix else str(k))
        elif isinstance(obj, list):
            for i, v in enumerate(obj):
                yield from walk_num(v, f"{prefix}[{i}]")
        elif isinstance(obj, (int, float)):
            yield prefix, obj
    for canon, keys in CONSTRAINT_KEYS.items():
        if canon in constraints:
            continue
        for key, v in walk_num(case):
            leaf = key.split(".")[-1].split("[")[0].lower()
            if leaf in keys:
                constraints.setdefault(canon, v)
    # task.md fallbacks
    if "max_slides" not in constraints:
        m = re.search(r"(?:不超过|至多|最多|上限|≤|<=)\s*(\d{1,2})\s*(?:页|张|slides?)", task_text, re.I) \
            or re.search(r"(\d{1,2})\s*(?:页|slides?)\s*(?:以内|上限|limit)", task_text, re.I)
        if m:
            constraints["max_slides"] = int(m.group(1))
    if "time_minutes" not in constraints:
        m = re.search(r"(\d{1,3})\s*(?:分钟|minutes|min\b)", task_text, re.I)
        if m:
            constraints["time_minutes"] = int(m.group(1))

    contract = case.get("output_contract") or case.get("outputs") or case.get("contract")
    case_id = case.get("case_id") or case.get("id") or os.path.basename(input_dir.rstrip("/\\"))

    manifest = {
        "case_id": case_id,
        "case_path": case_path,
        "case_raw": case,
        "task_text": task_text[:20000],
        "resources_yaml": find_resources_yaml(input_dir),
        "materials": materials,
        "referenced_paths": referenced,
        "template": template,
        "starting_deck": starting_deck,
        "constraints": constraints,
        "output_contract": contract,
        "output_dir": args.output,
        "work_dir": work,
    }
    out = os.path.join(work, "case_manifest.json")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print("case_id:", case_id)
    print("materials:", json.dumps([{k: m[k] for k in ("name", "role", "bytes") if k in m} for m in materials], ensure_ascii=False))
    print("template:", template)
    print("starting_deck:", starting_deck)
    print("constraints:", json.dumps(constraints, ensure_ascii=False))
    print("output_contract present:", contract is not None)
    print("resources_yaml:", manifest["resources_yaml"])
    print("manifest ->", out)
    if contract is None:
        print("WARNING: no output_contract found in case.json; agent must inspect case_raw and task text.", file=sys.stderr)


if __name__ == "__main__":
    main()