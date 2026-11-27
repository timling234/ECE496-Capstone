"""Small settings view; stored API keys never leave the Server."""
def connection_panel(cfg,csrf,esc):
    c=cfg['connection']
    return ('<section class="panel"><h2>AI settings</h2><h3>Provider</h3><form method="post" action="/llm/connection">'
        '<input type="hidden" name="csrf" value="'+csrf+'"><label>Review using <select name="provider">'+
        ''.join('<option value="'+value+'" '+('selected' if c['provider']==value else '')+'>'+label+'</option>' for value,label in [('local','Local model on Server'),('cloud','Cloud API (OpenAI-compatible)')])+
        '</select></label><p><label>API base URL <input type="url" name="base_url" value="'+esc(c['base_url'])+'" placeholder="https://api.example.com/v1" maxlength="500"></label></p>'
        '<p><label>Cloud model <input name="cloud_model" value="'+esc(c['cloud_model'])+'" maxlength="150"></label></p>'
        '<p><label>API key <input type="password" name="api_key" autocomplete="new-password" placeholder="'+('Saved — leave blank to keep' if c['key_configured'] else 'Enter API key')+'" maxlength="4096"></label></p>'
        '<label><input type="checkbox" name="clear_api_key">Remove saved API key</label><p><small>Cloud review sends post text to your selected provider and may incur API charges. Keys are encrypted in private Server storage. Saving makes no API request. Review policy and automation options below apply to either provider.</small></p>'
        '<button>Save AI connection</button></form>')
