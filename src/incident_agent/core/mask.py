import re


def mask(value):
    if isinstance(value, dict):
        return {
            k: (
                "[REDACTED]"
                if re.search(
                    r"(?i)secret|password|token|api.?key|authorization|customer|phone|email|address",
                    k,
                )
                else mask(v)
            )
            for k, v in value.items()
        }
    if isinstance(value, list):
        return [mask(x) for x in value]
    if isinstance(value, str):
        value = re.sub(
            r"(?<!\w)\+?\d{1,3}[ -]?\(\d{2,4}\)[ -]?\d{3,4}[ -]?\d{4}\b", "[REDACTED]", value
        )
        value = re.sub(
            r"(?i)\b(?:authorization|password|(?:access_|refresh_)?token|secret|api.?key|bearer)\b.*",
            "[REDACTED]",
            value,
        )
        return re.sub(r"[\w.+-]+@[\w.-]+|\b\d{10,15}\b|AIza[\w-]{30,}", "[REDACTED]", value)
    return value
