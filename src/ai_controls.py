"""Compact model controls; stored API keys never leave the Server."""
from .ai_credentials import PROVIDERS


def connection_panel(cfg,csrf,esc):
    return '<section class="panel source-editor"><h2>AI settings</h2>'


def model_options(cfg,installed,esc):
    available=dict(installed)
    local=cfg.get('local_model',cfg['model'])
    if local and local not in available:available[local]=0
    c=cfg['connection'];body='<optgroup label="Local models">'
    for name,size in available.items():
        body+='<option value="'+esc(name)+'" '+('selected' if c['provider']=='local' and name==local else '')+'>'+esc(name)+(' · %.1f GB'%(size/1e9) if size else '')+'</option>'
    body+='</optgroup>'
    for key in c.get('keys',[]):
        body+='<optgroup label="'+esc(key['label']+' · '+key['id'][:6])+'">'
        for model in key['models']:
            value='cloud:'+key['id']+':'+model
            body+='<option value="'+esc(value)+'" '+('selected' if c['provider']=='cloud' and key['active'] and model==c['cloud_model'] else '')+'>'+esc(model)+'</option>'
        body+='</optgroup>'
    return body


def add_key_controls(cfg,csrf,esc):
    body='<details class="add-model-option"><summary>Add API key for a cloud model</summary><form method="post" action="/llm/connection" data-add-api-key><input type="hidden" name="csrf" value="'+esc(csrf)+'"><input type="hidden" name="action" value="add">'
    body+='<label>Platform <select name="platform" data-api-platform>'+''.join('<option value="'+name+'">'+esc(label)+'</option>' for name,(label,_) in PROVIDERS.items())+'</select></label>'
    body+='<label data-custom-api-url hidden>API base URL <input type="url" name="base_url" placeholder="https://api.example.com/v1" maxlength="500"><small>Use a trusted provider with an authenticated /models endpoint.</small></label>'
    body+='<label>API key <input type="password" name="api_key" autocomplete="new-password" required maxlength="4096" placeholder="Enter API key"></label><button>Add</button><p><small>Add checks the connection and loads the model list. Then select a model above. Keys stay encrypted on Server and cannot be revealed. A key can support multiple models; access and billing depend on the provider.</small></p></form></details>'
    for key in cfg['connection'].get('keys',[]):
        status='Connection checked' if key['verified'] else 'Existing connection'
        body+='<div class="saved-api-key"><b>'+esc(key['label'])+'</b> · <code>********</code> · '+esc(key['id'][:6])+'<br><small>'+esc(key['base_url'])+' · '+status+' · '+str(len(key['models']))+' models</small><form method="post" action="/llm/connection"><input type="hidden" name="csrf" value="'+esc(csrf)+'"><input type="hidden" name="action" value="remove"><input type="hidden" name="key_id" value="'+esc(key['id'])+'"><button>Remove</button></form></div>'
    return body
