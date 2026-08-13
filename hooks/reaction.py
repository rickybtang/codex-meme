#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Codex Meme v0.1-alpha UserPromptSubmit hook and shared helpers."""

import json
import os
import random
import re
import secrets
import sys
import unicodedata
from datetime import datetime


def configure_utf8_stdio():
    """Codex hook pipes are UTF-8; Windows Python may otherwise use GBK."""
    for stream in (sys.stdin, sys.stdout):
        reconfigure = getattr(stream, "reconfigure", None)
        if not callable(reconfigure):
            continue
        try:
            reconfigure(encoding="utf-8")
        except Exception:
            pass


configure_utf8_stdio()


HERE = os.path.dirname(os.path.abspath(__file__))
CONFIG_PATH = os.path.join(HERE, "reaction.json")
MANIFEST_PATH = os.path.join(HERE, "manifest.json")
STATE_PATH = os.path.join(HERE, ".reaction_state.json")
LOG_PATH = os.path.join(HERE, "reaction.log")
LOG_MAX_BYTES = 2 * 1024 * 1024
PROTOCOL_VERSION = "codex-meme/0.1"
STATE_VERSION = 2
NO_HIT = -(10 ** 6)
ASSET_ID_PATTERN = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

DEFAULTS = {
    "enabled": True,
    "probability": 0.20,
    "cooldown_turns": 5,
    "warmup_turns": 2,
    "asset_roots": [],
    "allowed_extensions": [".png", ".jpg", ".jpeg", ".gif", ".webp"],
    "skip_keywords": [
        "自杀", "抑郁", "去世", "病危", "住院", "确诊", "癌",
        "事故", "报警", "遗嘱", "葬礼",
        "离婚", "分手", "裁员", "失业",
        "suicide", "depression", "died", "death", "terminal illness",
        "hospitalized", "diagnosed", "cancer", "accident", "funeral", "divorce",
        "breakup", "laid off", "unemployed",
    ],
    "skip_phrases": [
        "不要表情包", "别发表情包", "不要发表情包", "不要图片", "别发图片",
        "不要发图", "别发图", "纯文本", "只输出json", "仅输出json",
        "只返回json", "只给代码", "只输出代码", "只返回代码",
        "只给补丁", "只输出补丁", "只返回补丁", "不要markdown", "别用markdown",
        "no meme", "no memes", "don't send a meme", "do not send a meme",
        "don't send memes", "do not send memes", "no image", "no images",
        "don't send images", "do not send images", "plain text", "text only",
        "json only", "only json", "only valid json", "return only json",
        "output only json", "code only", "only code", "return only code",
        "output only code", "patch only", "only the patch", "return only the patch",
        "no markdown", "without markdown",
    ],
    "log": True,
    "max_sessions": 40,
    "workflow_scenes": {},
}

FORCE_PATTERN_ZH = re.compile(
    r"^(?:请|麻烦)?(?:你)?(?:"
    r"(?:给我)?(?:发|来|甩)(?:一|1)?(?:张|个)?(?:表情包|梗图)(?:给我|看看|一下|吧|呗|呀)?"
    r"|给我(?:一|1)?(?:张|个)(?:表情包|梗图)(?:吧|呗)?"
    r"|只(?:给我)?发(?:一|1)?(?:张|个)?(?:表情包|梗图)"
    r"|不(?:给我)?(?:发|来|甩|整)(?:一|1)?(?:张|个)?(?:表情包|梗图)(?:吗|么)"
    r"|你不应该(?:给我)?(?:发|来|甩|整)(?:一|1)?(?:张|个)?(?:表情包|梗图)(?:吗|么)"
    r"|要不(?:你)?(?:给我)?(?:发|来|甩|整)(?:一|1)?(?:张|个)?(?:表情包|梗图)(?:吧|呗|呀|吗|么)?"
    r")$"
)

FORCE_PATTERN_EN = re.compile(
    r"^(?:"
    r"(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
    r"(?:send|show|give|drop)\s+(?:me\s+)?(?:a|one)\s+"
    r"(?:meme|meme image|reaction image|reaction meme)(?:\s+please)?"
    r"|(?:how|what)\s+about\s+(?:a|one)\s+(?:meme|meme image|reaction image|reaction meme)"
    r"|why\s+not\s+(?:send|show|give|drop)\s+(?:me\s+)?(?:a|one)\s+"
    r"(?:meme|meme image|reaction image|reaction meme)"
    r"|why\s+no\s+(?:meme|meme image|reaction image|reaction meme)"
    r"|(?:a\s+)?(?:meme|meme image|reaction image|reaction meme)\s+please"
    r")$",
    re.IGNORECASE,
)

FOLLOWUP_PATTERN_ZH = re.compile(
    r"^(?:(?:(?:这个|这张)(?:不行|不好|不喜欢)|不要(?:这个|这张)))?"
    r"(?:"
    r"再(?:来|整|发|甩)(?:一|1)?(?:张|个|点)?(?:表情包|梗图|图片|图)?(?:别的|其他的|不一样的)?(?:看看|一下|吧|呗|呀)?"
    r"|(?:给我)?换(?:(?:一|1)?(?:张|个)(?:别的|其他的|不一样的)?|(?:别的|其他的|不一样的))(?:看看|一下|吧|呗|呀)?"
    r"|(?:来|整|发)(?:一|1)?(?:张|个)?(?:别的|其他的|不一样的)(?:看看|一下|吧|呗|呀)?"
    r"|(?:还|再)?有(?:(?:没有|没)(?:别的|其他的)?|(?:别的|其他的)(?:吗|么|没)?|(?:吗|么))"
    r"|别的呢"
    r"|下(?:一|1)张(?:表情包|梗图)?(?:吧|呗|呀)?"
    r"|下(?:一|1)个(?:表情包|梗图)(?:吧|呗|呀)?"
    r")$"
)

FOLLOWUP_PATTERN_EN = re.compile(
    r"^(?:"
    r"another(?:\s+(?:one|meme|reaction image))?"
    r"|one\s+more(?:\s+(?:one|meme|reaction image))?"
    r"|(?:send|show|give|drop)\s+(?:me\s+)?another(?:\s+(?:one|meme|reaction image))?"
    r"|(?:a\s+)?different\s+(?:one|meme|reaction image)"
    r"|(?:something|anything)\s+else"
    r"|(?:do\s+you\s+have|have\s+you\s+got|got)\s+another(?:\s+(?:one|meme|reaction image))?"
    r"|next\s+(?:one|meme|reaction image)"
    r")$",
    re.IGNORECASE,
)

DYNAMIC_ASSET_PATTERN_ZH = (
    r"(?:"
    r"动态(?:的)?(?:表情包|梗图|图片)?"
    r"|会动的(?:表情包|梗图|图片)?"
    r"|动图"
    r"|gif(?:格式)?(?:的)?(?:表情包|梗图|图)?"
    r")"
)

DYNAMIC_REQUEST_PATTERN_ZH = re.compile(
    r"^(?:请|麻烦)?(?:你)?(?:"
    r"(?:能|可以)?(?:给我)?(?:再)?(?:发|来|甩|整|换)(?:一|1)?(?:张|个|点)?"
    + DYNAMIC_ASSET_PATTERN_ZH
    + r"(?:给我|看看|一下|吧|呗|呀|吗|么)?"
    r"|(?:给我(?:一|1)?(?:张|个)?|(?:一|1)(?:张|个))"
    + DYNAMIC_ASSET_PATTERN_ZH
    + r"(?:吧|呗|呀)?"
    r"|(?:有|还有|有没有|还有没有)"
    + DYNAMIC_ASSET_PATTERN_ZH
    + r"(?:吗|么)?"
    r"|"
    + DYNAMIC_ASSET_PATTERN_ZH
    + r"(?:有吗|有没有|还有吗|还有没有|呢)"
    r"|不(?:给我)?(?:发|来|甩|整|换)(?:一|1)?(?:张|个|点)?"
    + DYNAMIC_ASSET_PATTERN_ZH
    + r"(?:吗|么)"
    r"|要不(?:你)?(?:给我)?(?:发|来|甩|整|换)(?:一|1)?(?:张|个|点)?"
    + DYNAMIC_ASSET_PATTERN_ZH
    + r"(?:吧|呗|呀|吗|么)?"
    r")$",
    re.IGNORECASE,
)

DYNAMIC_REQUEST_PATTERN_EN = re.compile(
    r"^(?:"
    r"(?:please\s+)?(?:(?:can|could|would|will)\s+you\s+(?:please\s+)?)?"
    r"(?:send|show|give|drop|swap|replace)\s+(?:me\s+)?(?:another|a|an|one)?\s*"
    r"(?:gif|animated gif|animated meme|animated reaction|moving meme|moving image)"
    r"|(?:do\s+you\s+have|have\s+you\s+got|got\s+any|is\s+there\s+(?:a|an)|are\s+there\s+any)\s+"
    r"(?:gif|gifs|animated gif|animated gifs|animated meme|animated memes|animated reaction|animated reactions)"
    r"|(?:how|what)\s+about\s+(?:a|an|one)\s+"
    r"(?:gif|animated gif|animated meme|animated reaction|moving meme|moving image)"
    r"|why\s+not\s+(?:send|show|give|drop)\s+(?:me\s+)?(?:a|an|one)\s+"
    r"(?:gif|animated gif|animated meme|animated reaction|moving meme|moving image)"
    r")$",
    re.IGNORECASE,
)


def quiet_exit():
    sys.exit(0)


def load_json(path, fallback):
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except Exception:
        return fallback


def _bounded_float(value, default, minimum, maximum):
    try:
        return min(maximum, max(minimum, float(value)))
    except (TypeError, ValueError):
        return default


def _bounded_int(value, default, minimum=0):
    try:
        return max(minimum, int(value))
    except (TypeError, ValueError):
        return default


def load_config():
    cfg = dict(DEFAULTS)
    loaded = load_json(CONFIG_PATH, {})
    if isinstance(loaded, dict):
        cfg.update(loaded)
    cfg["enabled"] = bool(cfg.get("enabled", True))
    cfg["probability"] = _bounded_float(cfg.get("probability"), DEFAULTS["probability"], 0.0, 1.0)
    cfg["cooldown_turns"] = _bounded_int(cfg.get("cooldown_turns"), DEFAULTS["cooldown_turns"])
    cfg["warmup_turns"] = _bounded_int(cfg.get("warmup_turns"), DEFAULTS["warmup_turns"])
    cfg["max_sessions"] = _bounded_int(cfg.get("max_sessions"), DEFAULTS["max_sessions"], 1)
    for key in ("asset_roots", "allowed_extensions", "skip_keywords", "skip_phrases"):
        if not isinstance(cfg.get(key), list):
            cfg[key] = list(DEFAULTS[key])
    if not isinstance(cfg.get("workflow_scenes"), dict):
        cfg["workflow_scenes"] = {}
    return cfg


def default_slot():
    return {
        "turn": 0,
        "last_hit": NO_HIT,
        "protocol_version": None,
        "pending_offer": None,
        "play_chain": False,
        "workflow_scene": "default",
    }


def normalize_slot(value):
    slot = default_slot()
    if isinstance(value, dict):
        slot["turn"] = _bounded_int(value.get("turn"), 0)
        try:
            slot["last_hit"] = int(value.get("last_hit", NO_HIT))
        except (TypeError, ValueError):
            slot["last_hit"] = NO_HIT
        protocol_version = value.get("protocol_version")
        slot["protocol_version"] = protocol_version if isinstance(protocol_version, str) else None
        pending = value.get("pending_offer")
        slot["pending_offer"] = pending if isinstance(pending, dict) else None
        slot["play_chain"] = value.get("play_chain") is True
        workflow_scene = value.get("workflow_scene")
        slot["workflow_scene"] = workflow_scene if isinstance(workflow_scene, str) else "default"
    return slot


def load_state():
    raw = load_json(STATE_PATH, {})
    sessions = {}
    if isinstance(raw, dict) and raw.get("version") == STATE_VERSION and isinstance(raw.get("sessions"), dict):
        source = raw["sessions"]
    elif isinstance(raw, dict):
        source = raw
    else:
        source = {}
    for session_id, value in source.items():
        if isinstance(session_id, str) and isinstance(value, dict):
            sessions[session_id] = normalize_slot(value)
    return {"version": STATE_VERSION, "sessions": sessions}


def get_session(state, session_id):
    sessions = state.setdefault("sessions", {})
    existing = sessions.pop(session_id, None)
    slot = normalize_slot(existing)
    sessions[session_id] = slot
    return slot


def save_state(state, cfg=None):
    cfg = cfg or load_config()
    sessions = state.get("sessions") if isinstance(state, dict) else None
    if not isinstance(sessions, dict):
        sessions = {}
    limit = max(1, int(cfg.get("max_sessions", 40)))
    if len(sessions) > limit:
        sessions = dict(list(sessions.items())[-limit:])
    payload = {"version": STATE_VERSION, "sessions": sessions}
    try:
        temp_path = STATE_PATH + ".tmp"
        with open(temp_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, separators=(",", ":"))
        os.replace(temp_path, STATE_PATH)
    except Exception:
        pass


def log_event(cfg, event_name, session_id=None, turn_id=None, turn=None, **extra):
    if not cfg.get("log"):
        return
    record = {
        "time": datetime.now().astimezone().isoformat(timespec="seconds"),
        "event": event_name,
    }
    if session_id:
        record["session_id"] = session_id
    if turn_id:
        record["turn_id"] = turn_id
    if turn is not None:
        record["turn"] = turn
    for key, value in extra.items():
        if value is not None:
            record[key] = value
    try:
        if os.path.exists(LOG_PATH) and os.path.getsize(LOG_PATH) >= LOG_MAX_BYTES:
            os.replace(LOG_PATH, LOG_PATH + ".1")
        with open(LOG_PATH, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n")
    except Exception:
        pass


def normalized_absolute_path(path):
    return os.path.abspath(path).replace("\\", "/")


def path_is_allowed(path, cfg):
    try:
        full = os.path.normcase(os.path.abspath(path))
        allowed_root = False
        for root in cfg.get("asset_roots", []):
            root_text = str(root).strip()
            if not root_text:
                continue
            root_full = os.path.normcase(os.path.abspath(root_text))
            try:
                if os.path.commonpath([full, root_full]) == root_full:
                    allowed_root = True
                    break
            except ValueError:
                continue
        if not allowed_root:
            return False
        allowed_extensions = {str(ext).lower() for ext in cfg.get("allowed_extensions", [])}
        if os.path.splitext(full)[1].lower() not in allowed_extensions:
            return False
        return os.path.isfile(full)
    except Exception:
        return False


def sanitize_label(value):
    text = "" if value is None else str(value)
    cleaned = []
    for character in text:
        if character.isspace():
            cleaned.append(" ")
        elif not unicodedata.category(character).startswith("C"):
            cleaned.append(character)
    return re.sub(r" +", " ", "".join(cleaned)).strip()[:80].rstrip()


def load_assets(cfg=None):
    cfg = cfg or load_config()
    raw = load_json(MANIFEST_PATH, [])
    if not isinstance(raw, list):
        return []
    assets = []
    seen_ids = set()
    seen_paths = set()
    for item in raw:
        if not isinstance(item, dict) or item.get("enabled") is False:
            continue
        raw_id = item.get("id", "")
        asset_id = "" if raw_id is None else str(raw_id).strip()
        label = sanitize_label(item.get("label", ""))
        raw_path_value = item.get("path", "")
        raw_path = "" if raw_path_value is None else str(raw_path_value).strip()
        if not ASSET_ID_PATTERN.fullmatch(asset_id) or not label or not raw_path:
            continue
        path = normalized_absolute_path(raw_path)
        if asset_id in seen_ids or path in seen_paths or not path_is_allowed(path, cfg):
            continue
        tags = item.get("tags") if isinstance(item.get("tags"), dict) else {}
        normalized_tags = {}
        for dimension, values in tags.items():
            if isinstance(dimension, str) and isinstance(values, list):
                normalized_tags[dimension] = [str(value).strip() for value in values if str(value).strip()]
        tagging = item.get("tagging") if isinstance(item.get("tagging"), dict) else {}
        assets.append({
            "id": asset_id,
            "label": label,
            "path": path,
            "tags": normalized_tags,
            "tagging": tagging,
        })
        seen_ids.add(asset_id)
        seen_paths.add(path)
    return assets


def parse_stdin_json():
    try:
        raw = sys.stdin.read()
    except Exception:
        return None
    if not raw or not raw.strip():
        return {}
    try:
        value = json.loads(raw)
        return value if isinstance(value, dict) else None
    except Exception:
        return None


def compact_prompt(prompt):
    compact = re.sub(r"\s+", "", prompt or "")
    return compact.strip("。！？!?~～.,，、；;：:")


def word_prompt(prompt):
    text = str(prompt or "").lower().replace("’", "'")
    text = re.sub(r"[。！？!?~～.,，、；;：:\"()\[\]{}]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def ascii_rule_matches(prompt_words, rule):
    normalized_rule = word_prompt(rule)
    if not normalized_rule:
        return False
    pattern = r"(?<![A-Za-z0-9_])" + re.escape(normalized_rule) + r"(?![A-Za-z0-9_])"
    return re.search(pattern, prompt_words) is not None


def skip_reason(prompt, cfg):
    lowered = str(prompt or "").lower().replace("’", "'")
    compact = compact_prompt(lowered)
    words = word_prompt(lowered)
    for keyword in cfg.get("skip_keywords", []):
        keyword_text = str(keyword).lower().strip()
        if not keyword_text:
            continue
        matched = (
            ascii_rule_matches(words, keyword_text)
            if keyword_text.isascii()
            else keyword_text in lowered
        )
        if matched:
            return "keyword"
    for phrase in cfg.get("skip_phrases", []):
        phrase_text = str(phrase).lower().strip()
        if not phrase_text:
            continue
        if phrase_text.isascii():
            matched = ascii_rule_matches(words, phrase_text)
        else:
            phrase_compact = compact_prompt(phrase_text)
            matched = bool(phrase_compact and phrase_compact in compact)
        if matched:
            return "phrase"
    return None


def is_forced_request(prompt):
    return bool(
        FORCE_PATTERN_ZH.fullmatch(compact_prompt(prompt))
        or FORCE_PATTERN_EN.fullmatch(word_prompt(prompt))
    )


def is_followup_request(prompt):
    return bool(
        FOLLOWUP_PATTERN_ZH.fullmatch(compact_prompt(prompt))
        or FOLLOWUP_PATTERN_EN.fullmatch(word_prompt(prompt))
    )


def requested_asset_kind(prompt):
    return "gif" if (
        DYNAMIC_REQUEST_PATTERN_ZH.fullmatch(compact_prompt(prompt))
        or DYNAMIC_REQUEST_PATTERN_EN.fullmatch(word_prompt(prompt))
    ) else None


def _contains_any(text, values):
    return any(str(value).lower() in text for value in values if str(value).strip())


def _contains_all(text, values):
    normalized = [str(value).lower() for value in values if str(value).strip()]
    return bool(normalized) and all(value in text for value in normalized)


def classify_workflow_scene(prompt, cfg, previous_scene="default"):
    """Classify a user message using configurable deterministic workflow rules."""
    text = str(prompt or "").lower().replace("’", "'")
    scenes = cfg.get("workflow_scenes", {})
    matches = []
    for name, rule in scenes.items():
        if name == "default" or not isinstance(rule, dict) or rule.get("enabled") is False:
            continue
        any_values = rule.get("keywords_any") if isinstance(rule.get("keywords_any"), list) else []
        all_values = rule.get("keywords_all") if isinstance(rule.get("keywords_all"), list) else []
        exclude_values = rule.get("exclude_any") if isinstance(rule.get("exclude_any"), list) else []
        if exclude_values and _contains_any(text, exclude_values):
            continue
        any_match = not any_values or _contains_any(text, any_values)
        all_match = not all_values or _contains_all(text, all_values)
        if any_match and all_match and (any_values or all_values):
            matches.append((int(rule.get("priority", 0)), name))
    if matches:
        return max(matches)[1]
    carry = scenes.get(previous_scene)
    if isinstance(carry, dict) and carry.get("carry_forward") is True:
        return previous_scene
    return "default"


def scene_settings(cfg, scene_name):
    scenes = cfg.get("workflow_scenes", {})
    rule = scenes.get(scene_name) if isinstance(scenes, dict) else None
    if not isinstance(rule, dict):
        rule = scenes.get("default") if isinstance(scenes.get("default"), dict) else {}
    return {
        "probability": _bounded_float(rule.get("probability"), cfg.get("probability", 0.20), 0.0, 1.0),
        "cooldown_turns": _bounded_int(rule.get("cooldown_turns"), cfg.get("cooldown_turns", 5)),
        "tags_any": [str(value).strip() for value in rule.get("tags_any", []) if str(value).strip()]
            if isinstance(rule.get("tags_any"), list) else [],
        "tags_all": [str(value).strip() for value in rule.get("tags_all", []) if str(value).strip()]
            if isinstance(rule.get("tags_all"), list) else [],
    }


def asset_tag_values(asset):
    values = set()
    for items in asset.get("tags", {}).values():
        if isinstance(items, list):
            values.update(str(item).lower() for item in items)
    return values


def filter_assets_by_tags(assets, tags_any=None, tags_all=None):
    tags_any = {str(value).lower() for value in (tags_any or [])}
    tags_all = {str(value).lower() for value in (tags_all or [])}
    if not tags_any and not tags_all:
        return assets
    exact = []
    any_matches = []
    for asset in assets:
        values = asset_tag_values(asset)
        if tags_all.issubset(values) and (not tags_any or values.intersection(tags_any)):
            exact.append(asset)
        elif tags_any and values.intersection(tags_any):
            any_matches.append(asset)
    if len(exact) >= 3:
        return exact
    combined = exact + [asset for asset in any_matches if asset not in exact]
    return combined if len(combined) >= 3 else assets


def filter_assets_by_kind(assets, asset_kind):
    if asset_kind == "gif":
        return [
            asset
            for asset in assets
            if os.path.splitext(str(asset.get("path") or ""))[1].lower() == ".gif"
        ]
    return assets


def build_offer(kind, turn_id, assets, asset_kind=None, scene="default"):
    nonce = secrets.token_hex(3)
    chosen = secrets.SystemRandom().sample(assets, 3)
    parts = []
    for asset in chosen:
        label = asset["label"].replace("|", "/").replace(";", "，")
        parts.append("%s=%s|%s" % (asset["id"], label, asset["path"]))
    signal = "[rx:%s] candidates: %s" % (nonce, " ; ".join(parts))
    pending = {
        "turn_id": turn_id or "",
        "nonce": nonce,
        "kind": kind,
        "asset_kind": asset_kind,
        "scene": scene,
        "candidate_ids": [asset["id"] for asset in chosen],
        "candidate_paths": [asset["path"] for asset in chosen],
    }
    return nonce, chosen, signal, pending


def output_additional_context(event_name, text):
    payload = {
        "hookSpecificOutput": {
            "hookEventName": event_name,
            "additionalContext": text,
        }
    }
    sys.stdout.write(json.dumps(payload, ensure_ascii=False, separators=(",", ":")))


def main():
    cfg = load_config()
    if not cfg.get("enabled"):
        quiet_exit()

    event = parse_stdin_json()
    if event is None:
        quiet_exit()

    session_id = str(event.get("session_id") or "default")
    turn_id = str(event.get("turn_id") or "")
    prompt = str(event.get("prompt") or "")
    state = load_state()
    slot = get_session(state, session_id)
    slot["turn"] += 1
    slot["pending_offer"] = None
    turn = slot["turn"]

    reason = skip_reason(prompt, cfg)
    if reason:
        slot["play_chain"] = False
        save_state(state, cfg)
        log_event(cfg, "SKIP", session_id, turn_id, turn, reason=reason)
        quiet_exit()

    previous_scene = slot.get("workflow_scene", "default")
    scene = classify_workflow_scene(prompt, cfg, previous_scene)
    slot["workflow_scene"] = scene
    settings = scene_settings(cfg, scene)
    asset_kind = requested_asset_kind(prompt)
    dynamic_forced = asset_kind == "gif"
    direct_forced = is_forced_request(prompt) or dynamic_forced
    # An explicit follow-up is a direct user request.  It must not depend on
    # whether the previous candidate was rendered successfully: the model may
    # have omitted the image even though the user still wants another one.
    followup_forced = is_followup_request(prompt)
    forced = direct_forced or followup_forced
    force_source = "followup" if followup_forced else ("direct" if direct_forced else None)
    slot["play_chain"] = False

    if not forced and turn <= int(cfg.get("warmup_turns", 2)):
        save_state(state, cfg)
        log_event(cfg, "MISS", session_id, turn_id, turn, reason="warmup")
        quiet_exit()

    last_hit = int(slot.get("last_hit", NO_HIT))
    if not forced and (turn - last_hit) <= settings["cooldown_turns"]:
        save_state(state, cfg)
        log_event(cfg, "COOL", session_id, turn_id, turn, since=turn - last_hit, scene=scene)
        quiet_exit()

    if not forced and random.random() >= settings["probability"]:
        save_state(state, cfg)
        log_event(cfg, "MISS", session_id, turn_id, turn, reason="probability", scene=scene,
                  probability=settings["probability"])
        quiet_exit()

    assets = filter_assets_by_kind(load_assets(cfg), asset_kind)
    assets = filter_assets_by_tags(assets, settings["tags_any"], settings["tags_all"])
    if len(assets) < 3:
        save_state(state, cfg)
        reason = "fewer_than_3_%s_assets" % asset_kind if asset_kind else "fewer_than_3_valid_assets"
        log_event(cfg, "ERROR", session_id, turn_id, turn, reason=reason)
        quiet_exit()

    kind = "FORCED" if forced else "OFFER"
    nonce, chosen, signal, pending = build_offer(kind, turn_id, assets, asset_kind, scene)
    slot["pending_offer"] = pending
    save_state(state, cfg)
    log_event(
        cfg,
        kind,
        session_id,
        turn_id,
        turn,
        nonce=nonce,
        candidate_ids=[asset["id"] for asset in chosen],
        trigger=force_source,
        asset_kind=asset_kind,
        scene=scene,
        probability=1.0 if forced else settings["probability"],
    )
    output_additional_context("UserPromptSubmit", signal)


if __name__ == "__main__":
    try:
        main()
    except SystemExit:
        raise
    except Exception:
        quiet_exit()
