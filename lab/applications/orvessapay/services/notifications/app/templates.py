TEMPLATES = {
    "otp_login": {
        "params": {"code"},
        "text": "OrvessaPay: {code} is your login code. It expires in 5 minutes. Never share this code with anyone.",
    },
    "otp_recovery": {
        "params": {"code"},
        "text": "OrvessaPay: {code} is your code to reset your password. If you did not ask for this, call us on 1300-00-0000.",
    },
    "password_changed": {
        "params": set(),
        "text": "OrvessaPay: your password was changed. If this was not you, call us on 1300-00-0000.",
    },
    "transfer_received": {
        "params": {"amount", "currency", "sender"},
        "text": "OrvessaPay: you received {currency} {amount} from {sender}.",
    },
    "payment_receipt": {
        "params": {"amount", "currency", "merchant"},
        "text": "OrvessaPay: you paid {currency} {amount} to {merchant}.",
    },
}


class TemplateError(ValueError):
    pass


def render(template, params):
    spec = TEMPLATES.get(template)
    if spec is None:
        raise TemplateError(f"unknown template {template}")
    missing = spec["params"] - set(params)
    if missing:
        raise TemplateError(f"missing parameters: {', '.join(sorted(missing))}")
    return spec["text"].format(**{k: params[k] for k in spec["params"]})
