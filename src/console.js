/* Same-origin console updates only. Polling never starts provider fetches or AI jobs. */
(() => {
  let busy = false, posting = false, dirty = false, timer;
  const main = () => document.querySelector('main');
  function toast(text, error = false) {
    document.querySelector('.console-toast')?.remove();
    const bar = document.createElement('div');
    bar.className = 'console-toast ' + (error ? 'toast-error' : 'toast-success');
    bar.setAttribute('role', error ? 'alert' : 'status');
    const message = document.createElement('span'); message.textContent = text;
    const close = document.createElement('button'); close.textContent = '×';
    close.setAttribute('aria-label', 'Dismiss notification'); close.onclick = () => bar.remove();
    bar.append(message, close); document.body.append(bar);
    if (!error) setTimeout(() => bar.remove(), 7000);
  }
  function notices(doc) {
    const notice = doc.querySelector('main > .notice');
    const text = notice?.textContent;
    const error = new URL(location.href).searchParams.get('error') === '1';
    notice?.remove();
    if (text) toast(text, error);
  }
  function clean(url) {
    const value = new URL(url); value.searchParams.delete('notice'); value.searchParams.delete('error');
    return value;
  }
  function focusNotification() {
    const query=new URL(location.href).searchParams;
    const selectors=query.has('reauth_source') ? ['[data-source-key]','sourceKey',query.get('reauth_source')] : query.has('focus_group') ? ['[data-group]','group',query.get('focus_group')] : ['article[data-post-id]','postId',query.get('focus_post')];
    if (!selectors[2]) return;
    const node=[...document.querySelectorAll(selectors[0])].find(node => node.dataset[selectors[1]]===selectors[2] && (!query.has('focus_platform') || node.dataset.platform===query.get('focus_platform')));
    if (node) { node.style.outline='2px solid #80bded'; node.scrollIntoView({block:'center'}); }
  }
  function replace(doc) {
    const fresh = doc.querySelector('main');
    if (!fresh || !main()) return false;
    const y = scrollY; main().replaceWith(fresh); scrollTo(0, y); return true;
  }
  function schedule() {
    clearTimeout(timer);
    if (!main()) return;
    const active = main().dataset.busy === 'true';
    const view = new URL(location.href).searchParams.get('view') || 'dashboard';
    if (view === 'mock') return;
    if (active || ['dashboard', 'sources', 'pending', 'testing', 'approved', 'rejected'].includes(view))
      timer = setTimeout(refresh, active ? 3000 : 15000);
  }
  async function refresh() {
    if (document.hidden || busy || posting || dirty || main()?.contains(document.activeElement) && document.activeElement.matches('input,textarea,select')) { schedule(); return; }
    busy = true;
    try {
      const response = await fetch(clean(location.href), {credentials: 'same-origin', signal: AbortSignal.timeout(15000)});
      if (!response.ok || new URL(response.url).pathname !== '/admin') return;
      const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
      const wasRunning = main()?.dataset.busy === 'true';
      if (posting || dirty || main()?.contains(document.activeElement) && document.activeElement.matches('input,textarea,select')) return;
      if (replace(doc) && wasRunning && main().dataset.busy !== 'true')
        toast(main().dataset.failed === 'true' ? 'Task finished with errors. See the results below.' : 'Task finished. Results updated.', main().dataset.failed === 'true');
    } catch (_) { /* Preserve the page through temporary connection failures. */ }
    finally { busy = false; schedule(); }
  }
  function updateMock() {
    const controls = document.querySelector('.mock-controls');
    if (!controls) return;
    const height = Math.round(Math.max(320, Math.min(1000, Number(document.getElementById('mock-height').value) || 620)));
    const width = document.getElementById('mock-width').value;
    const demo = new URL(controls.dataset.demoUrl, location.origin);
    demo.searchParams.set('sample', document.getElementById('mock-content').value === 'sample' ? '1' : '0');
    demo.searchParams.set('template', document.getElementById('mock-template').value);
    demo.searchParams.set('theme', document.getElementById('mock-theme').value);
    demo.searchParams.set('height', height);
    document.getElementById('mock-viewport').style.width = width + 'px';
    const feed = new URL(controls.dataset.feedUrl);
    const appearance = {accent: document.getElementById('mock-accent').value, font_size: Math.round(Math.max(12, Math.min(24, Number(document.getElementById('mock-font').value) || 16))), show_origin: document.getElementById('mock-origin').checked ? '1' : '0'};
    for (const [key, value] of Object.entries(appearance)) { demo.searchParams.set(key, value); feed.searchParams.set(key, value); }
    document.getElementById('mock-open').href = demo.href;
    const frame = document.getElementById('mock-frame'); frame.src = demo.href; frame.style.height = (height + 680) + 'px';
    const code = document.getElementById('mock-code');
    const embed = document.createElement('iframe'); embed.src = feed.href; embed.title = 'ASAP news'; embed.loading = 'lazy';
    embed.setAttribute('style', 'display:block;width:100%;height:' + height + 'px;border:0;border-radius:12px');
    code.value = embed.outerHTML;
  }
  function updateFeed() {
    const controls = document.querySelector('[data-feed-controls]'), list = document.querySelector('[data-feed-preview-list]');
    if (!controls || !list) return;
    const platforms = [...controls.querySelectorAll('input[name="feed_platform"]:checked')].map(input => input.value);
    const layout = controls.querySelector('[name="feed_layout"]').value;
    const unit=controls.querySelector('[name="feed_width_unit"]').value;
    const widthInput=controls.querySelector('[name="feed_width"]'),heightInput=controls.querySelector('[name="feed_height"]');
    widthInput.min=unit==='px'?'240':'10';widthInput.max=unit==='px'?'4096':'100';
    const width=Math.round(Math.max(Number(widthInput.min),Math.min(Number(widthInput.max),Number(widthInput.value)||(unit==='px'?1120:100))));
    const height=Math.round(Math.max(200,Math.min(2400,Number(heightInput.value)||620)));
    widthInput.value=width;heightInput.value=height;
    const size='width:'+width+unit+';height:'+height+'px;border:0';
    const locationUrl = new URL(location.href); locationUrl.searchParams.set('feed_platforms',platforms.join(',') || 'none'); locationUrl.searchParams.set('feed_layout',layout);
    locationUrl.searchParams.set('feed_width',width);locationUrl.searchParams.set('feed_width_unit',unit);locationUrl.searchParams.set('feed_height',height);
    history.replaceState(null,'',locationUrl);
    const labels = {x:'X',bluesky:'Bluesky',linkedin:'LinkedIn'};
    const groups = layout === 'separate' ? platforms.map(p => [labels[p],[p]]) : [['All selected platforms',platforms]];
    list.replaceChildren();
    if (!platforms.length) { const empty = document.createElement('p'); empty.textContent = 'No platforms selected.'; list.append(empty); return; }
    groups.forEach(([label, selected], index) => {
      const url = new URL(list.dataset.feedUrl); if (selected.length !== 3) url.searchParams.set('platforms',selected.join(','));
      const section = document.createElement('section'); section.className = 'panel';
      const heading = document.createElement('h3'); heading.textContent = label;
      const instruction = document.createElement('p'); instruction.textContent = 'Copy this code into your website:';
      const frame = document.createElement('iframe'); frame.src = url.href; frame.title = label + ' public feed preview'; frame.dataset.publicFeedFrame = '';
      frame.dataset.fixedHeight='';frame.style.cssText='display:block;'+size+';margin:0 auto;max-width:none';
      const viewport=document.createElement('div');viewport.style.cssText='max-width:100%;overflow:auto';viewport.append(frame);
      const embed = document.createElement('iframe'); embed.setAttribute('src',url.href); embed.title = 'ASAP news'; embed.setAttribute('style',size);
      const code = document.createElement('textarea'); code.id = 'feed-embed-code' + (index ? '-' + index : ''); code.readOnly = true; code.rows = 3; code.setAttribute('aria-label','Feed embed code'); code.style.cssText = 'width:100%;max-width:100%;font-family:monospace'; code.value = embed.outerHTML;
      const copy = document.createElement('button'); copy.type = 'button'; copy.dataset.copy = code.id; copy.textContent = 'Copy embed code';
      const title = document.createElement('h4'); title.textContent = 'Iframe preview';
      section.append(heading,instruction,code,copy,title,viewport); list.append(section);
    });
  }
  document.addEventListener('change', event => {
    if(event.target.matches('[data-api-platform]')){
      const custom=event.target.closest('form').querySelector('[data-custom-api-url]');
      custom.hidden=event.target.value!=='custom';custom.querySelector('input').required=!custom.hidden;
    }
    if (event.target.closest('[data-feed-controls]')) {
      if(event.target.name==='feed_width_unit')document.querySelector('[name="feed_width"]').value=event.target.value==='px'?1120:100;
      updateFeed();
    }
    else if (event.target.closest('.mock-controls')) updateMock();
  });
  let duplicateDrag;
  function finishDuplicateDrag(cancel=false) {
    if(!duplicateDrag)return;
    const {row,list,original,wasDirty,pointerId}=duplicateDrag;duplicateDrag=null;
    row.classList.remove('dragging');
    if(list.hasPointerCapture(pointerId))list.releasePointerCapture(pointerId);
    const changed=[...list.children].some((item,index)=>item!==original[index]);
    if(cancel){list.replaceChildren(...original);dirty=wasDirty;return;}
    if(changed){
      const form=list.closest('form');form.elements.namedItem('platform_order').value=[...list.children].map(item=>item.dataset.duplicatePlatform).join(',');form.requestSubmit();
    }else dirty=wasDirty;
  }
  document.addEventListener('pointerdown',event=>{
    const row=event.target.closest('[data-duplicate-platform]');
    if(!row || event.target.closest('button') || event.button!==0 || posting || duplicateDrag)return;
    const list=row.parentElement;
    duplicateDrag={row,list,original:[...list.children],wasDirty:dirty,pointerId:event.pointerId,startY:event.clientY};
    dirty=true;list.setPointerCapture(event.pointerId);event.preventDefault();
  });
  document.addEventListener('pointermove',event=>{
    const drag=duplicateDrag;if(!drag || drag.pointerId!==event.pointerId || Math.abs(event.clientY-drag.startY)<5)return;
    drag.row.classList.add('dragging');
    const before=[...drag.list.children].find(item=>item!==drag.row && event.clientY<item.getBoundingClientRect().top+item.getBoundingClientRect().height/2);
    drag.list.insertBefore(drag.row,before || null);
  });
  document.addEventListener('pointerup',event=>{if(duplicateDrag?.pointerId===event.pointerId)finishDuplicateDrag();});
  document.addEventListener('pointercancel',event=>{if(duplicateDrag?.pointerId===event.pointerId)finishDuplicateDrag(true);});
  document.addEventListener('lostpointercapture',event=>{if(duplicateDrag?.pointerId===event.pointerId)finishDuplicateDrag(true);});
  document.addEventListener('keydown',event=>{if(event.key==='Escape' && duplicateDrag)finishDuplicateDrag(true);});
  document.addEventListener('click', async event => {
    const resetFeed=event.target.closest('[data-reset-feed-controls]');
    if(resetFeed){
      const controls=resetFeed.closest('[data-feed-controls]');
      controls.querySelectorAll('[name="feed_platform"]').forEach(input=>input.checked=true);
      for(const [name,value] of Object.entries({feed_layout:'combined',feed_width:100,feed_width_unit:'%',feed_height:620}))controls.querySelector('[name="'+name+'"]').value=value;
      updateFeed();return;
    }
    const move=event.target.closest('[data-duplicate-move]');
    if(move){
      const row=move.closest('[data-duplicate-platform]'),list=row.parentElement,step=Number(move.dataset.duplicateMove);
      const sibling=step<0?row.previousElementSibling:row.nextElementSibling;if(!sibling)return;
      if(step<0)list.insertBefore(row,sibling);else list.insertBefore(sibling,row);
      const form=row.closest('form');form.elements.namedItem('platform_order').value=[...list.children].map(item=>item.dataset.duplicatePlatform).join(',');form.requestSubmit();return;
    }
    if (event.target.matches('[data-reset-text-colors]')) {
      const form=event.target.closest('form');
      form.querySelectorAll('input[name$="_color_custom"]').forEach(input => input.value='0');
      form.querySelectorAll('select[name$="_font"]').forEach(input => input.value='default');
      for (const [name,value] of Object.entries({accent:'#215e95',font_size:16,title_size:13,link_size:16})) form.elements.namedItem(name).value=value;
      form.requestSubmit();return;
    }
    const multi = event.target.closest('[data-multi-select]');
    if (multi) {
      const active = multi.getAttribute('aria-pressed') !== 'true';
      multi.setAttribute('aria-pressed', String(active)); multi.textContent = active ? 'Cancel selection' : 'Select posts';
      document.getElementById('post-bulk').hidden = !active;
      document.querySelectorAll('.post-select').forEach(label => { label.hidden = !active; label.querySelector('input').checked = false; });
      dirty = active; updateSelection(); return;
    }
    const button = event.target.closest('[data-copy]');
    if (!button) return;
    const field = document.getElementById(button.dataset.copy);
    try { await navigator.clipboard.writeText(field.value); toast('Embed code copied.'); }
    catch (_) { field.focus(); field.select(); toast('Code selected. Copy it using your keyboard.', true); }
  });
  addEventListener('message', event => {
    const frame = [...document.querySelectorAll('[data-public-feed-frame]')].find(node => node.contentWindow === event.source);
    if (!frame || frame.hasAttribute('data-fixed-height') || event.source !== frame.contentWindow || event.origin !== location.origin || event.data?.type !== 'asap-feed-height') return;
    const height = Number(event.data.height);
    if (Number.isFinite(height) && height > 0 && height < 50000) frame.style.height = Math.max(620, height) + 'px';
  });
  function updateSelection() {
    const boxes = [...document.querySelectorAll('.post-select input')];
    const count = boxes.filter(box => box.checked).length;
    const all = document.querySelector('[data-select-all]');
    if (all) { all.checked = boxes.length > 0 && count === boxes.length; all.indeterminate = count > 0 && count < boxes.length; }
    const label = document.querySelector('[data-selection-count]'); if (label) label.textContent = count + ' selected';
  }
  document.addEventListener('change', e => {
    if (e.target.matches('[data-select-all]')) document.querySelectorAll('.post-select input').forEach(box => box.checked = e.target.checked);
    if (e.target.matches('[data-select-all],.post-select input')) { dirty = true; updateSelection(); }
  });
  document.addEventListener('input', e => { if (e.target.closest('main form')) dirty = true; });
  document.addEventListener('change', e => { if (e.target.closest('main form')) dirty = true; });
  document.addEventListener('change', event => {
    if(event.target.matches('[data-recipient-input]')){commitRecipients(event.target);return;}
    if (event.target.matches('[data-auto-submit]') || event.target.form?.matches('[data-auto-save]')) {
      const form=event.target.form;
      if (event.target.dataset.customColor) form.elements.namedItem(event.target.dataset.customColor+'_color_custom').value='1';
      if (event.target.type==='checkbox') form.dataset.autoCheckbox=event.target.name;
      form.requestSubmit();
    }
  });
  function saveRecipients(box,addresses) {
    const chips=box.querySelector('[data-recipient-chips]');chips.replaceChildren();
    for(const address of addresses){
      const chip=document.createElement('span');chip.className='recipient-chip';chip.dataset.recipient=address;
      const label=document.createElement('span');label.textContent=address;
      const remove=document.createElement('button');remove.type='button';remove.dataset.removeRecipient='';remove.textContent='×';remove.setAttribute('aria-label','Remove '+address);
      chip.append(label,remove);chips.append(chip);
    }
    box.querySelector('[name="recipient"]').value=addresses.join('\n');
    const form=box.closest('form');form.dataset.recipientEdit='1';dirty=true;form.requestSubmit();
  }
  function commitRecipients(input) {
    if(posting || !input.value.trim())return;
    const box=input.closest('[data-recipients]');
    const addresses=[...box.querySelectorAll('[data-recipient]')].map(chip=>chip.dataset.recipient);
    const additions=input.value.split(/[,;\n]+/).map(value=>value.trim()).filter(Boolean);
    if(additions.some(value=>value.length>254 || !/^[^\s@<>;,]+@[^\s@<>;,]+\.[^\s@<>;,]+$/.test(value))){
      input.setCustomValidity('Enter a valid email address.');input.reportValidity();return;
    }
    for(const address of additions)if(!addresses.some(old=>old.toLowerCase()===address.toLowerCase()))addresses.push(address);
    if(addresses.length>20){input.setCustomValidity('Use at most 20 email addresses.');input.reportValidity();return;}
    input.setCustomValidity('');input.value='';saveRecipients(box,addresses);
  }
  document.addEventListener('input',event=>{if(event.target.matches('[data-recipient-input]'))event.target.setCustomValidity('');});
  document.addEventListener('keydown',event=>{
    if(!event.target.matches('[data-recipient-input]'))return;
    if(['Enter',',',';'].includes(event.key)){event.preventDefault();commitRecipients(event.target);}
  });
  document.addEventListener('paste',event=>{
    if(!event.target.matches('[data-recipient-input]') || !/[,;\n]/.test(event.clipboardData?.getData('text') || ''))return;
    setTimeout(()=>commitRecipients(event.target),0);
  });
  document.addEventListener('click',event=>{
    const remove=event.target.closest('[data-remove-recipient]');
    if(!remove || posting)return;
    const box=remove.closest('[data-recipients]'),address=remove.closest('[data-recipient]').dataset.recipient;
    saveRecipients(box,[...box.querySelectorAll('[data-recipient]')].map(chip=>chip.dataset.recipient).filter(value=>value!==address));
  });
  function showConnection(form, provider) {
    const name={linkedin:'LinkedIn',bluesky:'Bluesky',x:'X'}[provider];
    posting=true;dirty=true;clearTimeout(timer);form.dataset.connecting='true';
    const bar=document.createElement('div');bar.dataset.connectionProgress='';
    bar.setAttribute('role','status');bar.setAttribute('aria-live','polite');
    bar.style.cssText='position:fixed;top:80px;left:50%;transform:translateX(-50%);z-index:10000;display:flex;align-items:center;gap:12px;padding:16px 22px;max-width:90vw;box-sizing:border-box;border:1px solid #a8c9ee;border-radius:12px;background:rgba(238,246,255,.96);color:#183b60;box-shadow:0 8px 30px #102b4930;backdrop-filter:blur(12px)';
    const spinner=document.createElement('span');spinner.setAttribute('aria-hidden','true');
    spinner.style.cssText='display:inline-block;width:20px;height:20px;flex-shrink:0;border:3px solid #bdd6ef;border-top-color:#1767b2;border-radius:50%';
    if(spinner.animate)spinner.animate([{transform:'rotate(0deg)'},{transform:'rotate(360deg)'}],{duration:900,iterations:Infinity});
    const text=document.createElement('span');text.textContent='Connecting to '+name+'… Please don’t refresh your browser.';
    bar.append(spinner,text);document.body.append(bar);form.setAttribute('aria-busy','true');
    form.querySelectorAll('button').forEach(button=>{if(!button.disabled){button.dataset.connectionDisabled='';button.disabled=true;}});
    // Paint the indicator before native navigation waits for the provider handshake.
    requestAnimationFrame(()=>requestAnimationFrame(()=>HTMLFormElement.prototype.submit.call(form)));
  }
  addEventListener('pageshow',()=>{
    if(!document.querySelector('[data-connection-progress]'))return;
    document.querySelectorAll('[data-connection-progress]').forEach(node=>node.remove());
    document.querySelectorAll('[data-connecting]').forEach(form=>{delete form.dataset.connecting;form.removeAttribute('aria-busy');});
    document.querySelectorAll('[data-connection-disabled]').forEach(button=>{button.disabled=false;delete button.dataset.connectionDisabled;});
    posting=false;dirty=false;schedule();
  });
  document.addEventListener('submit', async event => {
    const form = event.target;
    if (form.method.toLowerCase() !== 'post') return;
    const url = new URL(form.action);
    const connection=url.pathname.match(/^\/(linkedin|bluesky|x)\/connect$/);
    if(url.origin===location.origin && connection){
      event.preventDefault();if(posting || form.dataset.connecting)return;
      if(event.submitter?.name){const field=document.createElement('input');field.type='hidden';field.name=event.submitter.name;field.value=event.submitter.value;form.append(field);}
      showConnection(form,connection[1]);return;
    }
    if (url.origin !== location.origin || ['/logout','/linkedin/pages','/linkedin/select'].includes(url.pathname)) return;
    event.preventDefault(); if (posting) return;
    posting = true; clearTimeout(timer);
    const buttons = [...form.querySelectorAll('button')];
    const addKeyButton=form.matches('[data-add-api-key]') ? buttons[0] : null;
    const addKeyLabel=addKeyButton?.innerHTML;
    if(addKeyButton)addKeyButton.innerHTML='<span class="fetch-spinner" aria-hidden="true"></span>Checking…';
    const fetchButton=url.pathname==='/fetch' ? buttons[0] : null;
    const fetchLabel=fetchButton?.innerHTML;
    const testDuration=url.pathname==='/dev-task' ? form.closest('[data-test-id]')?.querySelector('[data-test-duration]') : null;
    const previousDuration=testDuration?.innerHTML;
    if(testDuration)testDuration.innerHTML='<span class="fetch-spinner" aria-hidden="true"></span>Starting…';
    if(fetchButton){fetchButton.innerHTML='<span class="fetch-spinner" aria-hidden="true"></span>Fetching…';fetchButton.setAttribute('aria-busy','true');}
    const body = new URLSearchParams(new FormData(form));
    if (event.submitter?.name) body.set(event.submitter.name, event.submitter.value);
    const automatic = form.dataset.autoCheckbox;
    const switches = [...document.querySelectorAll('[data-auto-submit],form[data-auto-save] input,form[data-auto-save] select,form[data-auto-save] textarea')].filter(input => !input.disabled);
    let saved = false;
    switches.forEach(input => input.disabled = true);
    buttons.forEach(button => button.disabled = true);
    try {
      const response = await fetch(url, {method:'POST', body, credentials:'same-origin', headers:{'X-ASAP-Console':'1'}, signal:AbortSignal.timeout(30000)});
      const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
      if (!response.ok) {
        toast(doc.querySelector('p')?.textContent || doc.querySelector('h1')?.textContent || 'Request failed. Please try again.', true);
      } else if (new URL(response.url).pathname === '/admin' && doc.querySelector('main')) {
        const note = doc.querySelector('main > .notice');
        const message = note?.textContent || 'Request accepted.'; note?.remove();
        if (new URL(response.url).searchParams.get('error') === '1') {
          toast(message, true);
        } else {
          saved = true; replace(doc); dirty = false;
          if(form.dataset.recipientEdit)document.querySelector('[data-recipient-input]')?.focus();
          history.replaceState(null, '', clean(response.url)); toast(message);
        }
      } else {
        toast('Your session may have expired. Sign in again to continue.', true);
      }
    } catch (_) { toast('Could not confirm the result. Check the connection before trying again.', true); }
    finally {
      if (automatic && !saved) { const input = form.elements.namedItem(automatic); if (input?.type === 'checkbox') input.checked = input.defaultChecked; }
      if(!saved && addKeyButton){addKeyButton.innerHTML=addKeyLabel;form.elements.namedItem('api_key').value='';}
      if(!saved && testDuration)testDuration.innerHTML=previousDuration;
      if(!saved && fetchButton){fetchButton.innerHTML=fetchLabel;fetchButton.removeAttribute('aria-busy');}
      if (!saved) form.querySelectorAll('input[type=radio]').forEach(input => input.checked = input.defaultChecked);
      delete form.dataset.autoCheckbox;
      switches.forEach(input => input.disabled = false);
      buttons.forEach(button => button.disabled = false); posting = false; schedule();
    }
  });
  focusNotification(); notices(document); history.replaceState(null, '', clean(location.href)); schedule();
})();
