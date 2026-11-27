(() => {
  const panel=document.querySelector('[data-connection-poll]');
  if(!panel)return;
  const url=new URL(panel.dataset.connectionPoll,location.origin);
  if(url.origin!==location.origin)return;
  const clean=new URL(url);clean.searchParams.delete('progress');
  history.replaceState(null,'',clean.pathname+clean.search);
  const message=document.getElementById('connection-message');
  const started=Date.now();let failures=0;
  const leave=notice=>location.replace('/admin?view=sources&notice='+encodeURIComponent(notice));
  async function check(){
    if(Date.now()-started>=180000){leave('Bluesky connection timed out. Please Authenticate again.');return;}
    const controller=new AbortController();const timeout=setTimeout(()=>controller.abort(),10000);
    try{
      const response=await fetch(url,{cache:'no-store',signal:controller.signal});
      if(!response.ok){leave('Connection expired or interrupted. Please Authenticate again.');return;}
      const job=await response.json();failures=0;
      if(job.target){
        const target=new URL(job.target,location.origin);
        if(target.origin===location.origin && target.pathname==='/admin'){location.replace(target.href);return;}
        throw Error('Invalid connection response');
      }
      if(Date.now()-started>=60000)message.textContent='Still connecting. This is taking a little longer than usual.';
    }catch(error){
      failures++;
      if(failures>=3){leave('Connection interrupted. Please Authenticate again.');return;}
      message.textContent='Reconnecting… Please don’t refresh your browser.';
    }finally{clearTimeout(timeout);}
    setTimeout(check,1500);
  }
  check();
})();
