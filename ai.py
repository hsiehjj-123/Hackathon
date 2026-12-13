"""Report triage: Qwen (DashScope) extraction with an offline heuristic fallback."""
import json
import os
import re

try:
    import dashscope
    from dashscope import Generation

    DASHSCOPE_AVAILABLE = True
except ImportError:  # The app still runs in demo mode without the SDK installed.
    DASHSCOPE_AVAILABLE = False

DASHSCOPE_MODEL = "qwen-plus"

SYSTEM_PROMPT = """You are an AI intake assistant for an elderly welfare organization.
Analyze unstructured welfare reports and extract key information into STRICT JSON.
Output ONLY the JSON object - no markdown, no explanations, no text outside the JSON.
The JSON must have exactly these keys:
- "resident_name": string (e.g. "Mr. Tan Ah Kow") or "Unknown"
- "address": string (e.g. "Blk 45 Marine Parade #05-12") or "Unknown"
- "concerns": array of short strings describing the welfare signals (max 5)
- "urgency_score": integer from 1 to 10 (10 = immediate life-threatening emergency, 1 = minor observation)
- "ai_reasoning": one or two sentences explaining why this score was given based on the concerns."""


class AIExtractionError(RuntimeError):
    pass


def _configure_dashscope():
    """Point the SDK at the same region as the API key, when configured."""
    base_url = os.getenv("DASHSCOPE_BASE_URL", "").strip()
    if base_url:
        dashscope.base_http_api_url = base_url
    return base_url


def _api_error(status, message):
    text = f"DashScope error {status}: {message}"
    lowered = (message or "").lower()
    if status == 401:
        text += (
            " Check that the API key belongs to the same region as the endpoint"
            " (Singapore keys need DASHSCOPE_BASE_URL=https://dashscope-intl.aliyuncs.com/api/v1)."
        )
    elif status == 403 and "eligible" in lowered:
        text += (
            " Model Studio is not activated for this account/region, or this is a reseller account."
            " With the primary Alibaba Cloud account, open modelstudio.console.alibabacloud.com/ap-southeast-1,"
            " select the Singapore region and accept the service agreement to activate it."
            " Token/Coding Plan keys cannot be used by this app."
        )
    return text


def analyse_report(report_text, api_key=""):
    """Return (extracted_details, mode). Mode is one of 'qwen', 'demo' or 'fallback'."""
    if api_key:
        if not DASHSCOPE_AVAILABLE:
            data = _extract_with_heuristics(report_text)
            data["ai_reasoning"] += " (The dashscope SDK is not installed, so local heuristics were used.)"
            return data, "fallback"
        try:
            return _extract_with_qwen(report_text, api_key), "qwen"
        except Exception as exc:
            data = _extract_with_heuristics(report_text)
            detail = str(exc).splitlines()[0][:160]
            data["ai_reasoning"] += f" (Qwen call failed: {detail}. Local heuristics were used.)"
            return data, "fallback"
    return _extract_with_heuristics(report_text), "demo"


def check_qwen(api_key):
    if not DASHSCOPE_AVAILABLE:
        return False, "The dashscope SDK is not installed. Run pip install -r requirements.txt."
    _configure_dashscope()
    dashscope.api_key = api_key
    try:
        response = Generation.call(
            model=DASHSCOPE_MODEL,
            messages=[{"role": "user", "content": "Reply with the single word OK."}],
            result_format="message",
        )
    except Exception as exc:
        return False, f"Connection failed: {str(exc).splitlines()[0][:160]}"
    if getattr(response, "status_code", None) != 200:
        return False, _api_error(getattr(response, "status_code", "unknown"), getattr(response, "message", "no message"))
    reply = response.output.choices[0].message.content.strip()
    return True, f"Qwen API reachable. Test reply: {reply[:40]}"


def _extract_with_qwen(report_text, api_key):
    _configure_dashscope()
    dashscope.api_key = api_key
    response = Generation.call(
        model=DASHSCOPE_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": report_text},
        ],
        result_format="message",
    )
    if getattr(response, "status_code", None) != 200:
        raise AIExtractionError(
            _api_error(getattr(response, "status_code", "unknown"), getattr(response, "message", "no message"))
        )
    content = response.output.choices[0].message.content
    return _normalise(_parse_json(content))


def _parse_json(raw):
    text = (raw or "").strip()
    text = re.sub(r"^```(?:json)?\s*", "", text)
    text = re.sub(r"\s*```$", "", text)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start != -1 and end > start:
            return json.loads(text[start : end + 1])
        raise AIExtractionError("Qwen did not return valid JSON.") from None


def _normalise(data):
    if not isinstance(data, dict):
        raise AIExtractionError("Qwen returned JSON that was not an object.")
    name = str(data.get("resident_name") or "Unknown").strip() or "Unknown"
    address = str(data.get("address") or "Unknown").strip() or "Unknown"
    raw_concerns = data.get("concerns") or []
    if isinstance(raw_concerns, str):
        raw_concerns = [raw_concerns]
    concerns = [str(item).strip() for item in raw_concerns if str(item).strip()][:5] or ["General welfare check"]
    try:
        score = int(round(float(data.get("urgency_score", 5))))
    except (TypeError, ValueError):
        score = 5
    score = max(1, min(10, score))
    reasoning = str(data.get("ai_reasoning") or "No reasoning provided.").strip()
    return {
        "resident_name": name,
        "address": address,
        "concerns": concerns,
        "urgency_score": score,
        "ai_reasoning": reasoning,
    }


# (pattern, concern label, weight) - used only when Qwen is unavailable.
SIGNALS = [
    (r"\bnot (?:been )?seen|haven'?t seen|hasn'?t been seen|no one has seen\b", "Not seen recently", 3),
    (r"\blights? (?:are |is )?(?:always )?off|no (?:electricity|power|lights)\b", "No lights / electricity", 2),
    (r"\b(?:strong|bad) smell|stench\b", "Strong smell reported", 2),
    (r"\b(?:unanswered|no answer|not answering|didn'?t answer|no response)\b", "Unanswered calls", 2),
    (r"\bfell\b|\bfallen\b|fall(?:en)? risk", "Recent fall / fall risk", 3),
    (r"\bhospital(?:ised|ized)?\b", "Recently hospitalised", 3),
    (r"\bbedbound|immobile|wheelchair\b", "Mobility concerns", 2),
    (r"\blives? alone|living alone|no caregiver|alone at home\b", "Living alone", 1),
    (r"\bdementia|forgetful|cognitive\b", "Possible cognitive decline", 2),
    (r"\bmedic(?:ation|ine)s?\b", "Medication concerns", 2),
    (r"\bno food\b|\bhungry\b|\bmeals?\b|\bgroceries\b", "Food / meal support needed", 1),
    (r"\bhoard(?:ing)?\b|\bclutter\b", "Hoarding / clutter", 1),
    (r"\bemergency\b|\bimmediately\b|\bcollapse[ds]?\b|\bunconscious\b", "Emergency wording", 3),
    (r"\babuse\b|\bneglect\b|\binjur(?:y|ed)\b", "Possible injury or neglect", 3),
]

NAME_PATTERN = re.compile(
    r"\b(?:Mr|Mrs|Ms|Mdm|Madam|Dr)\.?\s+[A-Z][a-zA-Z'-]*(?:\s+[A-Z][a-zA-Z'-]*){0,2}\b"
)
BLOCK_PATTERN = re.compile(
    r"(?i:Blk|Block)\s*\d+[A-Za-z]?(?:[,\s]+[A-Z][A-Za-z]*(?:\s+[A-Z0-9][A-Za-z0-9]*){0,4})?"
)
UNIT_PATTERN = re.compile(r"#\s*\d{1,2}-\d{1,4}")


def _extract_with_heuristics(text):
    name_match = NAME_PATTERN.search(text)
    resident_name = re.sub(r"\s+", " ", name_match.group(0)).strip() if name_match else "Unknown"

    address = "Unknown"
    block_match = BLOCK_PATTERN.search(text)
    if block_match:
        address = re.sub(r"\s+", " ", block_match.group(0)).strip(" ,.")
        unit_match = UNIT_PATTERN.search(text)
        if unit_match:
            unit = unit_match.group(0).replace(" ", "")
            if unit not in address:
                address = f"{address} {unit}"

    concerns = []
    weight = 0
    for pattern, label, signal_weight in SIGNALS:
        if re.search(pattern, text, re.IGNORECASE) and label not in concerns:
            concerns.append(label)
            weight += signal_weight
    if not concerns:
        concerns = ["General welfare check"]

    score = max(1, min(10, 3 + weight))
    reasoning = (
        f"Local heuristic scoring detected {len(concerns)} welfare signal(s): "
        f"{', '.join(concerns)}."
    )
    return {
        "resident_name": resident_name,
        "address": address,
        "concerns": concerns,
        "urgency_score": score,
        "ai_reasoning": reasoning,
    }
