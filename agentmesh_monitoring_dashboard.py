"""Render the sanitized local operations view."""

from html import escape


def quota_label(values):
    if values['limit'] is None:
        return f"{values['reserved']} reserved · limit unknown"
    return f"{values['reserved']} / {values['limit']} reserved · {values['remaining']} remaining"


def render(snapshot):
    states = ''.join(
        f"<li><b>{escape(name)}</b><span>{escape(str(service['port']))}</span>"
        f"<strong class=\"{'ready' if service['ready'] else 'hold'}\">{'Ready' if service['ready'] else 'Check required'}</strong></li>"
        for name, service in snapshot['services'].items())
    rows = ''.join('<tr><th scope="row">' + escape(provider) + '</th>' + ''.join(
        '<td>' + escape(quota_label(bucket[dimension])) + '</td>' for dimension in ('rpm', 'tpm', 'daily')) + '</tr>'
        for provider, bucket in snapshot['quota'].items())
    services_at = escape(snapshot['status_checked_at'])
    rendered_at = escape(snapshot['quota_checked_at'])
    owner_result = 'Verified' if snapshot['owner_archive_verified'] else 'Verification pending'
    offsite_result = 'Verified' if snapshot['off_device_verified'] else 'Download readback pending'
    return f'''<!doctype html>
<html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'">
<title>AgentMesh operations</title>
<style>
:root {{ color-scheme:dark; font-family: system-ui, sans-serif; background:#141a1d; color:#e9f0ed; }}
main {{ max-width:1100px; margin:40px auto; padding:0 24px 32px; }}
h1 {{ font-size:clamp(1.8rem,4vw,3rem); margin-bottom:6px; }}
h2 {{ font-size:1.1rem; margin:0 0 12px; }}
p {{ color:#beccc8; max-width:68ch; line-height:1.5; }}
section {{ border:1px solid #35434a; background:#1c2428; border-radius:8px; margin:20px 0; padding:20px; }}
ul {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(150px,1fr)); gap:12px; padding:0; list-style:none; }}
li {{ display:grid; gap:6px; background:#253136; padding:12px; border-radius:6px; }}
li span {{ color:#beccc8; }} .ready {{ color:#a2e7c6; }} .hold {{ color:#ffcf82; }}
.scroll {{ overflow-x:auto; }} table {{ border-collapse:collapse; width:100%; min-width:590px; }}
th,td {{ padding:10px 12px; text-align:left; border-bottom:1px solid #35434a; }}
dt {{ color:#beccc8; }} dd {{ margin:0 0 8px; }}
</style>
<main><h1>AgentMesh operations</h1><p>Private read-only snapshot. Service status observed {services_at}.</p>
<section><h2>Gateway services</h2><ul>{states}</ul></section>
<section><h2>Local quota reservations</h2><p>Read at {rendered_at}. These rolling counters track local reservations. Provider-reported usage and charges are unavailable here.</p>
<div class="scroll"><table><thead><tr><th scope="col">Provider</th><th scope="col">Requests/min</th><th scope="col">Tokens/min</th><th scope="col">Requests/day</th></tr></thead><tbody>{rows}</tbody></table></div></section>
<section><h2>Recovery and startup</h2><dl><dt>Owner archive decryption</dt><dd>{owner_result}</dd><dt>Off-device archive copy</dt><dd>{offsite_result}</dd><dt>Startup fixtures passed</dt><dd>{escape(str(snapshot['startup_fixtures'] or 'Unavailable'))}</dd></dl></section>
</main></html>
'''
